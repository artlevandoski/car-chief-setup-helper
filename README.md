<p align="center">
  <img src="docs/images/banner.png" alt="Car Chief Setup Helper" width="100%">
</p>

<p align="center">
  <b>Tell it how the car feels. It gives you one change to try.</b><br>
  A setup notebook and adviser for iRacing, on your racing PC or an iPad at the rig.
</p>

<p align="center">
  <a href="https://github.com/artlevandoski/car-chief-setup-helper/releases/latest/download/CarChief-Portable.zip"><b>Download for Windows</b></a>
  &nbsp;·&nbsp;
  <a href="https://github.com/artlevandoski/car-chief-setup-helper/releases">All versions</a>
  &nbsp;·&nbsp;
  <a href="CHANGELOG.md">What's new</a>
  &nbsp;·&nbsp;
  <a href="#get-started">Get started</a>
</p>

Car Chief helps you build and improve open setups. It starts with the **ARCA Menards Series** car, and more cars are planned.

> **Still being tested:** reading from iRacing has been checked with saved telemetry, but not yet in a live session. Compare the numbers with iRacing's garage before you rely on them.

## What it does

| Screen | What you get |
|---|---|
| **At the track** | Tap tight, good or loose for entry, center and exit. Get one change to try, then mark it better, same or worse. |
| **Pit stop** | A large tight or loose card to read during a race. Ovals only. |
| **Setup sheet** | Every garage setting, what it does, and what your edits should do to the car. |
| **History** | Every run and every version, with what changed and how it went. |
| **Setting guide** | Plain explanations of every setting and condition. |

It also reads the garage, conditions and tires from iRacing, and lets teammates share setups as files.

![At the track: a suggested change, checked against iRacing's garage](docs/images/at-the-track.png)

![Pit stop: a large card for a tight or loose car](docs/images/pit-stop.png)

## Get started

1. [Download `CarChief-Portable.zip`](https://github.com/artlevandoski/car-chief-setup-helper/releases/latest/download/CarChief-Portable.zip) on your racing PC.
2. Right-click it, choose **Extract All**, and put the folder somewhere like Documents. Don't run it from inside the zip or from Program Files.
3. Open the `CarChief` folder and double-click `CarChief.exe`. If Windows says it protected your PC, choose **More info**, then **Run anyway**.
4. If Windows Firewall asks, allow **private networks**. Without that, an iPad can't connect.

Nothing is installed. The app's icon sits near the clock: use it to open the app, start it with Windows, or quit.

### Connect an iPad

1. Put the iPad on the same network as the PC.
2. On the PC, open **Settings** in Car Chief and press **Show code**.
3. Follow the steps on screen.

If the PC's address changes later, connect again. Reserving its address in your router prevents that.

**Firewall answered wrong?** Open Windows Security > Firewall & network protection > Allow an app through firewall, and tick Private for CarChief.

## Use it with iRacing

With the car loaded in iRacing on the same PC, Car Chief can read the whole garage. The buttons work from the iPad too.

| Button | What it does |
|---|---|
| **New setup > Start from iRacing** | Copies the track and every number. |
| **Setup sheet > Load from iRacing** | Updates the sheet. Press Save setup to keep it as a new version. |
| **At the track > Check iRacing's garage** | Checks off the change you're trying, warns if something else moved, and saves it. |
| **At the track > Read from iRacing** | Fills in the time of day, weather, track, fuel and session. |
| **At the track > Read tires** | Fills in temps and tread for all four tires. iRacing only takes new readings when you pit. |
| **History > Put in iRacing** | Copies a version's own `.sto` file into a `Car Chief` folder in your iRacing setups. It never replaces a file. |

iRacing doesn't let other programs change the garage or write setup files, so you still make the changes yourself.

<details>
<summary><b>Keeping iRacing's setup file with a version</b></summary>

For Put in iRacing to work on a version, save the setup in iRacing first, then save it in Car Chief, or press **Keep iRacing file** on History. Fixed setups have no file to keep. Exports include the files, so teammates can use Put in iRacing too.

</details>

<details>
<summary><b>How exact the numbers are</b></summary>

iRacing reports lengths in whole millimeters, so they can be off by about 0.02 inch, and a very small toe change may not show. The rear sway bar for road courses still has to be typed in.

</details>

## Tips

- **Learn a setting:** tap it on the setup sheet to see what a higher or lower number does. On a blank setup, press Enter to move to the next one.
- **Know where advice comes from:** each rule is marked as from the iRacing car manual or as general practice.
- **Plus and minus buttons:** their step sizes are starting guesses, so check them against iRacing's garage.
- **Conditions:** if they changed a lot between runs, the advice tells you.
- **Pit stops:** the manual doesn't cover them, so that card is general practice. Try it in practice first.
- **Ask your own AI app:** this copies your setup, runs and question as text, to paste into ChatGPT, Claude or Gemini. Car Chief doesn't connect to any AI service, but your AI app's own limits or charges may apply.

## Share a setup

1. Open the setup, go to **Setup sheet**, then **Details**, and press **Export for a teammate**.
2. Send them the file.
3. They press **Import** in the Garage. Notes, runs and history come along.

## Your data, updates and moving

Everything is in the `Data` folder next to `CarChief.exe`. Quit the app before you copy, move or update it.

- **Back up:** copy `Data`.
- **Update:** unzip the new version over the folder. The download has no `Data` folder, so yours stays.
- **Move:** move the whole folder. On a different PC, connect your iPad again.
- **Share the app:** send the download link, not your own folder, which has your setups in it.

<details>
<summary><b>Coming from version 0.3 or earlier</b></summary>

- **Installed version (0.1 or 0.2):** copy `setup-helper.db` from `%LOCALAPPDATA%\SetupHelperData` into `Data`, then uninstall the old one.
- **`SetupHelper.exe` (0.3.0):** quit it and copy its `Data` folder into the new `CarChief` folder.

</details>

## For developers

<details>
<summary><b>Run, test and build</b></summary>

You need Python 3.13 on Windows. In PowerShell, from this folder:

```powershell
py -3.13 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt pytest httpx
```

| Task | Command |
|---|---|
| Run it | `python desktop.py` |
| Test it | `python -m pytest` |
| Try it with a saved telemetry file | `python tools/replay_ibt.py file.ibt` |
| Build the exe | `powershell -ExecutionPolicy Bypass -File packaging\build.ps1` |

</details>

<details>
<summary><b>Release a new version</b></summary>

Change the number in `app/__init__.py`, add a list for it at the top of `CHANGELOG.md`, commit, and push `master`. GitHub builds and tests it, then puts the portable zip and that list on the Releases page. Pushing without changing the number replaces that version's download.

</details>

<details>
<summary><b>Add a car</b></summary>

Copy `app/cars/arca.json` and change the id, name, sections, actions, targets, help, sheet_checks, conditions, views, steps, driver, pit and garage. `garage` maps each setting to its name in iRacing's data. Tire limits are `wear_gap` and `inside_hotter_max` under `targets`, and the plus and minus step sizes are under `steps`.

</details>

## Credits

The Barlow fonts in `app/static/fonts` are under the SIL Open Font License, included there. Car Chief is not made or endorsed by iRacing or ARCA.
