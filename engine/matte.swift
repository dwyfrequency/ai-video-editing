// Person matte for green-screen layouts: Apple Vision person segmentation, run locally (no green screen needed).
//
// usage: matte <video> <width> <height>
// Writes one 8-bit grayscale frame (width x height, 255 = person) per video frame to stdout as raw bytes, in
// display orientation. Pipe it into ffmpeg: -f rawvideo -pix_fmt gray -s WxH -r <fps> -i -
// Build: swiftc -O engine/matte.swift -o engine/matte   (setup.sh does this)
import AVFoundation
import CoreImage
import Foundation
import Vision

let args = CommandLine.arguments
guard args.count == 4, let outW = Int(args[2]), let outH = Int(args[3]) else {
    FileHandle.standardError.write("usage: matte <video> <width> <height>\n".data(using: .utf8)!)
    exit(2)
}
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

let request = VNGeneratePersonSegmentationRequest()
request.qualityLevel = .accurate  // offline render: take the best edges
request.outputPixelFormat = kCVPixelFormatType_OneComponent8
let ctx = CIContext(options: [.workingColorSpace: NSNull()])
let gray = CGColorSpaceCreateDeviceGray()
var buf = [UInt8](repeating: 0, count: outW * outH)
let out = FileHandle.standardOutput

while let sample = output.copyNextSampleBuffer() {
    guard let px = CMSampleBufferGetImageBuffer(sample) else { continue }
    let handler = VNImageRequestHandler(cvPixelBuffer: px, options: [:])
    try? handler.perform([request])
    guard let mask = request.results?.first?.pixelBuffer else {
        buf.withUnsafeMutableBytes { $0.initializeMemory(as: UInt8.self, repeating: 0) }
        out.write(Data(buf))
        continue
    }
    // mask is in the stored (unrotated) orientation: rotate like the video, then scale to the requested size
    var img = CIImage(cvPixelBuffer: mask)
    let srcW = CGFloat(CVPixelBufferGetWidth(px)), srcH = CGFloat(CVPixelBufferGetHeight(px))
    img = img.transformed(by: CGAffineTransform(scaleX: srcW / img.extent.width, y: srcH / img.extent.height))
    if !transform.isIdentity {
        // preferredTransform is in a top-left coordinate space; CoreImage is bottom-left
        let flip = CGAffineTransform(scaleX: 1, y: -1).translatedBy(x: 0, y: -srcH)
        img = img.transformed(by: flip.concatenating(transform))
        let r = img.extent
        img = img.transformed(by: CGAffineTransform(translationX: -r.minX, y: -r.minY))
        let h = img.extent.height
        img = img.transformed(by: CGAffineTransform(scaleX: 1, y: -1).translatedBy(x: 0, y: -h))
    }
    img = img.transformed(by: CGAffineTransform(scaleX: CGFloat(outW) / img.extent.width,
                                                y: CGFloat(outH) / img.extent.height))
    img = img.transformed(by: CGAffineTransform(translationX: -img.extent.minX, y: -img.extent.minY))
    buf.withUnsafeMutableBytes { p in
        ctx.render(img, toBitmap: p.baseAddress!, rowBytes: outW, bounds: CGRect(x: 0, y: 0, width: outW, height: outH),
                   format: .L8, colorSpace: gray)
    }
    out.write(Data(buf))
}
if reader.status == .failed {
    FileHandle.standardError.write("read failed: \(String(describing: reader.error))\n".data(using: .utf8)!)
    exit(1)
}
