# Memory of what the robots saw

Write the store that keeps every sighting and can answer: where's the red box, and who saw it?

Bhavya assigned this to Allison Z. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/s4

## Steps

1. **Save:** Add every sighting to one database and never change it.
   - Do steps 1 and 5 of the setup guide
   - Your package `hive_world` is there with a first test. Check that `uv run pytest desktop/perception/world` passes
   - It's one SQLite file. The picture of the world is worked out from it, so you can always build it again
2. **Same box?:** Decide which sightings show the same box.
   - Use the places and how sure each place is
   - If two or more boxes are within the limit and the size fits, match none and keep the question open
3. **Answer:** Find an object by its words, and say who saw it and when.
   - More questions: where is a robot, how do things relate, what's new since change number 120?
   - Write the README with one example for each question
4. **Test scene:** One red box, five gray ones, one drone, one rover.
   - The drone sees color, the rover doesn't
   - The red box has to stay red after the rover saw it in gray
5. **Speed:** Time the answers with 10,000 sightings in there.
   - 1,000 questions should take less than 2 s
   - Write the time into the README

## What I need from you

- The store with its tests
- A README with one example for each question

## Links

- [Sighting format](../../../contracts/perception/observation.schema.json)
- [Object format](../../../contracts/perception/belief.schema.json)
- [Setup guide](../../../docs/setup.md)
- [How to get your stuff on GitHub](../../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Same object | places fit within the 99 % limit: squared distance, weighed by how sure each is, under 9.21 |
| Found or unclear | the best one has to fit at least twice as well as the second |
| Boxes | 127 mm, centers at least 0.65 m apart |
| Kept once seen | color, class and size |
| Place | counts from the newest robot that could see it |
| What a belief can be | observed, predicted, stale, contested or declared |

## You're done when

- `uv run pytest desktop/perception/world` passes
- Six real boxes seen 50 times each by two robots turn into six objects, no more and no fewer
- "Red box" finds the right one, "box" says several fit, "blue box" says we looked everywhere and found none
- A gray camera that claims a color is refused
- Playing the log twice gives exactly the same world, and every answer says who saw it and how old it is

## Not part of your task

- Finding things in pictures. Aryan P. does that
- The ROS program around the store, and the live map
- Deleting an object. It can only become old or contested

Stuck? Ask Adam E. first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
