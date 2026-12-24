# Roadmap

Current version: 0.7.0. The exe was built on the normal PC and starts there (December 23, 2026). It has not been tried with iRacing running.

## Now: get a working exe, on the normal PC
- [x] Set up Python and run the tests.
- [x] Build the exe with `packaging\build.ps1` and fix whatever fails.
- [x] Unzip `CarChief-Portable.zip` outside this folder and start it as a trial copy. It's in `G:\Projects\Car Chief Trial`.
- [x] Try the iRacing buttons with `tools/replay_ibt.py` and Arthur's Daytona file.
- [ ] Check the icon near the clock: Open, Connect an iPad, Start with Windows, Open data folder, Quit.
- [ ] Connect the iPad. Check the firewall prompt, the code, and the Home Screen icon.

## Next: test on the racing PC, with iRacing running
Copy `CarChief-Portable.zip` over, unzip it outside Program Files, start it, and connect the iPad to that copy. Nothing else needs installing there.

Use the ARCA car in a test session with an open setup saved in iRacing.
- [ ] New setup > Start from iRacing. Compare every number with the garage screen.
- [ ] Setup sheet > Load from iRacing after changing one thing.
- [ ] At the track > Check iRacing's garage while trying a suggestion.
- [ ] History > Put in iRacing, then load that file from the garage's Car Chief folder. This is the least certain step.
- [ ] Read tires after a pit stop, and again after returning to the garage without stopping.
- [ ] Try the pit stop card's wedge advice, and note which way the pit menu's numbers move the car.
- [ ] Note how far one click moves each setting, then correct `steps` in `app/cars/arca.json`.

## Then: put it on GitHub
- [ ] Add `.github/workflows/build.yml`. It couldn't be copied to Arthur's PC remotely. Its text is in the handoff note in the Dropbox inbox. Ask him first.
- [ ] Create the repository `car-chief` and push with Sourcetree.
- [ ] Check that GitHub builds it and that Releases has `CarChief-Portable.zip`.
- [ ] Have one teammate try it.

## Later (ideas, not decided)
- More cars. Arthur wants this eventually; which one is next isn't decided.
- Map the road course rear sway bar, once there's a telemetry file from a road course.
- Better tire limits. In 22 laps at Daytona the right rear lost about 1 point of tread, so the 5-point wear check will rarely say anything there.
- Lap times and long runs, read from telemetry.
- Garage 61. It has laps and telemetry; its setup access looked limited to team data packs when last checked.
- Signing the exe, to avoid the Windows warning.
