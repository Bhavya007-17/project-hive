# Find the red box

Write three simple filters without AI: red box, blue landing pad, box shapes.

Bhavya assigned this to Aryan P. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/s8

## Steps

1. **Test pictures:** Write a generator that makes pictures with a known answer.
   - Do steps 1 and 5 of the setup guide
   - Your package `hive_filters` is there with a first test. Check that `uv run pytest desktop/perception/filters` passes
   - Boxes at random places, bright and dim light, shadow, blur, a box cut by the edge
   - Make LiDAR point clouds the same way
2. **Red:** Find the red patches in the drone's picture.
   - Give the outline of each patch and say how sure it is
   - In warm light gray can look red, so check the saturation too
3. **Blue pad:** Find the middle of the landing pad.
   - Say which way it's turned
   - The pad is strong blue with a white ring and an H
4. **Box shapes:** Find box-sized shapes in the rover's LiDAR points.
   - Remove the floor, group the points, fit a box to each group
   - One cloud is thin, so join several before you group
5. **Hit rate:** Count the hits and misses of each filter.
   - Give each filter a settings file and its card, like `filter_card--red_patch.json` in `contracts/perception/examples`
   - A filter that can't know the answer says "unknown" and why, never "nothing there"
   - Write the README with a picture of each filter at work and its hit rate

## What I need from you

- Three filters with tests. Each result fits `contracts/perception/observation.schema.json`
- A README with one picture for each filter

## Links

- [OpenCV color example](https://github.com/opencv/opencv/blob/4.x/doc/tutorials/imgproc/threshold_inRange/threshold_inRange.markdown)
- [Open3D](https://github.com/isl-org/Open3D)
- [Setup guide](../../../docs/setup.md)
- [How to get your stuff on GitHub](../../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Red in OpenCV | the hue scale goes from 0 to 179, and red lies at both ends |
| Pad | 1.0 × 1.0 m, white ring and H with lines of 80 mm or more |
| Box | cube of 127 mm. The smallest that counts in a color picture is 12 pixels wide |
| Speed | 5 color pictures a second, 848 × 480 or 728 × 544 pixels, so under 100 ms for each on your laptop |
| LiDAR | about 12 clouds a second |

## You're done when

- `uv run pytest desktop/perception/filters` passes
- In 500 pictures it finds every red box that's fully visible, and never calls a gray box red
- It finds the pad in every picture that shows it whole, with its middle within 5 cm
- In every generated cloud each box gives exactly one group, and its sides are right within 2 cm
- A gray picture gives "unknown: this sensor cannot see color"

## Not part of your task

- AI models. They come after the first demo
- Limits tuned to our real camera. We measure them in the lab, so keep them in the settings file
- The ROS program around the filters

Stuck? Ask Adam E. first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
