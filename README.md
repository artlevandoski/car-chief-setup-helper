# Car Chief Setup Helper

Open setup notebook and adviser for iRacing. It runs on your racing PC and you use it in a browser, on that PC or on an iPad at the rig. Starts with the ARCA Menards Series car.

## Get started (for drivers)
1. Download `CarChief-Portable.zip` from the Releases page.
2. Right-click it, choose Extract All, and put the folder somewhere like Documents. Don't run it from inside the zip or from Program Files.
3. Open the folder and double-click `CarChief.exe`. If Windows says it protected your PC, choose More info, then Run anyway.
4. If Windows Firewall asks, allow **private networks**. Without that, an iPad can't connect.

Nothing is installed. The app's icon sits near the clock: use it to open the app, start it with Windows, or quit.

**iPad:** on the PC, open Settings and press Show code, then follow the steps on screen. Both need to be on the same network. If the PC's address changes later, connect again; reserving its address in your router prevents that.

**Firewall answered wrong?** Windows Security > Firewall & network protection > Allow an app through firewall > tick Private for CarChief.

## Share a setup
Open it, go to Setup sheet, then Details, and press Export for a teammate. Send them that file. Your teammate presses Import a setup in the Garage. Notes, runs and history come along.

## What each setting does
On the setup sheet, tap any setting to see what it does and what a higher or lower number changes. Type a value or use the plus and minus buttons; on a blank setup, press Enter to move to the next setting. The buttons' step sizes are starting guesses, kept under `steps` in the car's file, so match them to iRacing's garage. As you edit, the page shows what your changes should do to the car and warns when something goes against the manual. **Setting guide** lists every setting.

## Pit stop card
Open a setup and choose **Pit stop** for a large tight or loose card to use during a race. The manual doesn't cover pit stops, so it's general practice: check which adjustments your pit menu has. It's for ovals, so road course setups don't show it.

## iRacing's garage
With the car loaded in iRacing on this PC, Car Chief can read the whole garage. It works from the iPad too.
- **New setup > Start from iRacing** copies the track and every number.
- **Setup sheet > Load from iRacing** updates the sheet. Press Save setup to keep it as a new version.
- **At the track > Check iRacing's garage** checks off the change you're trying, warns if something else moved, and saves it.
- **History > Put in iRacing** copies a version's own `.sto` file into a `Car Chief` folder in your iRacing setups, where you load it from the garage. It never replaces a file.

iRacing doesn't let other programs change the garage or write setup files, so you still make changes in iRacing. For Put in iRacing to work on a version, save the setup in iRacing first, then save it in Car Chief (or press **Keep iRacing file** on History). Fixed setups have no file to keep. Exports include the files, so teammates can use Put in iRacing too.

iRacing reports lengths in whole millimeters, so they can be off by about 0.02 inch, and a very small toe change may not show. The rear sway bar for road courses still has to be typed in.

## Tire readings
After a run, enter the right side's inside, middle and outside temps and the tread left. **Read tires** fills them in from iRacing, which only takes new readings when you pit. Car Chief compares wear front to rear and looks at camber. The limits (`wear_gap` and `inside_hotter_max` under `targets` in the car's file) are starting points you can change.

## Conditions
When you log a run, open **Conditions** and press **Read from iRacing** to fill in the time of day, sky, track and air temperature, wind, humidity, track rubber, fuel and session. It works from the iPad too, as long as iRacing is in a session on the PC running Car Chief. It only reads, and never controls iRacing. If conditions changed a lot between runs, the advice tells you.

## Ask your own AI app (optional)
On the At the track tab, open **Ask your own AI app** and press Copy question. It copies the setup, runs and your question as text to paste into ChatGPT, Claude or Gemini. Car Chief doesn't connect to any AI service.

## Your data, moving and updating
Everything is in the `Data` folder next to `CarChief.exe`. Quit the app before you copy, move or update it.
- **Back up:** copy `Data`.
- **Move:** move the whole folder. On a different PC, connect your iPad again.
- **Update:** unzip the new version over the folder. The download has no `Data` folder, so yours stays.
- **Share the app:** send the original zip, not your own folder, which has your setups in it.
- **Coming from the installed version (0.1 or 0.2):** copy `setup-helper.db` from `%LOCALAPPDATA%\SetupHelperData` into `Data`, then uninstall the old one.
- **Coming from `SetupHelper.exe` (0.3.0):** quit it and copy its `Data` folder into the new `CarChief` folder.

## Release a new version
Change the number in `app/__init__.py`, commit, and push `main`. GitHub builds and tests it, then puts the portable zip on the Releases page. Pushing without changing the number replaces that version's download.

## Work on the code
`pip install -r requirements.txt pytest httpx`, then `python desktop.py` to run it or `python -m pytest` to test it. `python tools/replay_ibt.py file.ibt` runs it against a saved telemetry file, so iRacing doesn't have to be open. To build the exe on your own PC, run `powershell -ExecutionPolicy Bypass -File packaging\build.ps1`.
To add a car, copy `app/cars/arca.json` and change the id, name, sections, actions, targets, help, sheet_checks, conditions, views, steps, driver, pit and garage. `garage` maps each setting to its name in iRacing's data.

The Barlow fonts in `app/static/fonts` are under the SIL Open Font License, included there. Rules marked `"manual"` come from the iRacing ARCA manual; `"general"` ones are common setup practice.
