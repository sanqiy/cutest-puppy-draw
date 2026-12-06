# Strategy — Draw the Cutest Puppy

The judge picks the cuter image at first glance, weighing cuteness first,
then craft, originality and fit. So the whole image is built around one
instant "aww": a huge round puppy face filling the frame, oversized
sparkling eyes, floppy brown ears, blush cheeks, a shiny nose and a pink
tongue peeking out, plus a pink bow for a distinctive touch.

Craft: a soft yellow-to-pink gradient sky, fluffy clouds, gold sparkle
stars, tiny flowers and floating hearts keep the scene clean and warm
without competing with the face. The puppy is drawn entirely with code
(ellipses, rotated ellipses, polygons, bezier curves) in pure Python
stdlib — no image files, no network — and the program self-checks the
output (1024x1024, valid PNG, ≤ 1 MiB) before writing it.
