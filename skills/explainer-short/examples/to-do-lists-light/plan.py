"""The same 11 s script as examples/to-do-lists, in the light look: "Most to-do lists are too long. You write twenty things and
finish three. So start with three. Everything else can wait."  Set SRC, FPS and N to your own take and move the times to your words."""
LOOK = "light"
SRC = "/path/to/your-take.mp4"
FPS = 25
N = 275

SEGS = [            # (start, end, "B" board | "C" close-up)
    (0.00, 3.00, "B"),
    (3.00, 5.00, "C"),
    (5.00, 9.00, "B"),
    (9.00, 11.00, "C"),
]
ZOOMS = {3.00: (1.00, [(3.80, 0.80, 1.15)]), 9.00: (1.12, [(9.00, 0.70, 1.00)])}
MORPHS = [3.00, 5.00]          # the card grows into the first close-up and shrinks back; the last one is a hard cut
CAPTIONS = """
Most *to-do lists* | are too *long.*
You write | *twenty things* | and finish *three.*
So *start* | with *three.*
Everything else | can *wait.*
"""
