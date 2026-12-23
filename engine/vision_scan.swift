// Faces and on-screen text in a video with Apple Vision. Runs locally, no API keys.
//
// usage: vision_scan <video> [every_sec=1.0] [ocr_every=2]
// Writes one JSON line per sampled frame to stdout:
//   {"t": 12.0, "w": 1920, "h": 1080,
//    "faces": [[x, y, w, h], ...],                        // pixels, top-left origin, display orientation
//    "text":  [{"s": "Some text", "b": [x, y, w, h], "c": 0.98}, ...]}   // only on OCR samples
// Text is read on every `ocr_every`-th sample (it is the slow part); faces on every sample.
// Build: swiftc -O engine/vision_scan.swift -o engine/vision_scan   (setup.sh does this)
import AVFoundation
import CoreImage
import Foundation
import Vision

let args = CommandLine.arguments
guard args.count >= 2 else {
    FileHandle.standardError.write("usage: vision_scan <video> [every_sec] [ocr_every]\n".data(using: .utf8)!)
    exit(2)
}
let every = args.count > 2 ? Double(args[2]) ?? 1.0 : 1.0
let ocrEvery = args.count > 3 ? Int(args[3]) ?? 2 : 2

let asset = AVURLAsset(url: URL(fileURLWithPath: args[1]))
let sema = DispatchSemaphore(value: 0)
var track: AVAssetTrack?
var transform = CGAffineTransform.identity
Task {
    track = try? await asset.loadTracks(withMediaType: .video).first
    if let t = track { transform = (try? await t.load(.preferredTransform)) ?? .identity }
    sema.signal()
}
sema.wait()
guard let vt = track, let reader = try? AVAssetReader(asset: asset) else {
    FileHandle.standardError.write("no video track\n".data(using: .utf8)!)
    exit(1)
}
let output = AVAssetReaderTrackOutput(track: vt, outputSettings: [
    kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA,
])
output.alwaysCopiesSampleData = false
reader.add(output)
reader.startReading()

// Vision's orientation for the stored pixels, so boxes come back in display orientation
func orientation(_ t: CGAffineTransform) -> CGImagePropertyOrientation {
    switch (t.a, t.b, t.c, t.d) {
    case (0, 1, -1, 0): return .right
    case (0, -1, 1, 0): return .left
    case (-1, 0, 0, -1): return .down
    default: return .up
    }
}
let orient = orientation(transform)
let ciCtx = CIContext(options: [.workingColorSpace: NSNull()])
let out = FileHandle.standardOutput
var next = 0.0
var n = 0

func px(_ r: CGRect, _ w: Double, _ h: Double) -> [Int] {
    // Vision: normalized, bottom-left origin -> pixels, top-left origin
    [Int(r.minX * w), Int((1 - r.maxY) * h), Int(r.width * w), Int(r.height * h)]
}

while let sample = output.copyNextSampleBuffer() {
    let t = CMTimeGetSeconds(CMSampleBufferGetPresentationTimeStamp(sample))
    if t + 0.001 < next { continue }
    next = (t / every).rounded(.down) * every + every
    guard let pb = CMSampleBufferGetImageBuffer(sample) else { continue }
    var w = Double(CVPixelBufferGetWidth(pb)), h = Double(CVPixelBufferGetHeight(pb))
    if orient == .left || orient == .right { swap(&w, &h) }

    let handler = VNImageRequestHandler(cvPixelBuffer: pb, orientation: orient, options: [:])
    let faceReq = VNDetectFaceRectanglesRequest()
    var reqs: [VNRequest] = [faceReq]
    let textReq = VNRecognizeTextRequest()
    let doText = n % ocrEvery == 0
    if doText {
        textReq.recognitionLevel = .accurate
        textReq.usesLanguageCorrection = false
        textReq.minimumTextHeight = 0.008
        reqs.append(textReq)
    }
    try? handler.perform(reqs)
    var rec: [String: Any] = ["t": (t * 100).rounded() / 100, "w": Int(w), "h": Int(h)]
    rec["faces"] = (faceReq.results ?? []).map { px($0.boundingBox, w, h) }
    // a colour print of the area around each face (3x3 grid of average colours over a box 2.4x the face): (tells people apart by their background)
    let img = CIImage(cvPixelBuffer: pb).oriented(orient)
    let ext = img.extent
    rec["prints"] = (faceReq.results ?? []).map { f -> [Int] in
        let b = f.boundingBox  // normalized, bottom-left origin, display orientation
        let cx = b.midX * ext.width, cy = b.midY * ext.height
        let side = max(b.width * ext.width, b.height * ext.height) * 2.4
        var out: [Int] = []
        for gy in 0..<3 {
            for gx in 0..<3 {
                let r = CGRect(x: cx - side / 2 + CGFloat(gx) * side / 3, y: cy - side / 2 + CGFloat(gy) * side / 3,
                               width: side / 3, height: side / 3).intersection(ext)
                if r.isNull || r.width < 2 || r.height < 2 { out += [0, 0, 0]; continue }
                var px = [UInt8](repeating: 0, count: 4)
                let avg = img.applyingFilter("CIAreaAverage", parameters: [kCIInputExtentKey: CIVector(cgRect: r)])
                ciCtx.render(avg, toBitmap: &px, rowBytes: 4, bounds: CGRect(x: 0, y: 0, width: 1, height: 1),
                             format: .RGBA8, colorSpace: nil)
                out += [Int(px[0]), Int(px[1]), Int(px[2])]
            }
        }
        return out
    }
    if doText {
        rec["text"] = (textReq.results ?? []).compactMap { o -> [String: Any]? in
            guard let c = o.topCandidates(1).first else { return nil }
            return ["s": c.string, "b": px(o.boundingBox, w, h), "c": (Double(c.confidence) * 100).rounded() / 100]
        }
    }
    if let d = try? JSONSerialization.data(withJSONObject: rec) {
        out.write(d)
        out.write("\n".data(using: .utf8)!)
    }
    n += 1
}
if reader.status == .failed {
    FileHandle.standardError.write("read failed: \(String(describing: reader.error))\n".data(using: .utf8)!)
    exit(1)
}
