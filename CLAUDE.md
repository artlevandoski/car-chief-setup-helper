# Car Chief Setup Helper

A portable Windows app that helps Arthur build open setups for iRacing. It runs a small web server on his racing PC, and he uses it in a browser there or on an iPad at the rig. It starts with the ARCA car; more cars come later. Teammates each run their own copy.

Project notes, decisions and artwork are in Dropbox: `C:\Dropbox\AI Projects\Car Chief`. Read `docs/Project Guide.md` there for why things are the way they are. What to do next is in `docs/ROADMAP.md` here.

## Two PCs
This project is developed and built on Arthur's normal PC. iRacing runs on a separate racing PC, and the finished app must run there, because it can only read iRacing on the same computer. Don't expect iRacing, or its setups folder, on this PC. Test iRacing features here with `tools/replay_ibt.py`. For live tests, give Arthur steps to copy `dist\CarChief-Portable.zip` to the racing PC. His real setups live in the racing PC's copy.

## Working with Arthur
- Give exact step-by-step instructions, written for a beginner.
- He uses Sourcetree. Don't commit or push. Give him a commit message whenever files change.
- Keep the app portable: no installer, nothing written outside its own folder except the setup files he asks to put in iRacing.
- Don't add an AI service or API key. He had that removed. "Ask your own AI app" only copies text.
- Keep `README.md` current. It is the main page on GitHub and the only README. When a change affects what a driver sees or does, update it in the same commit, including the pictures in `docs/images`.
- Give every new version its own list in `CHANGELOG.md`, under `## number (date)`, in words a driver understands. GitHub copies it onto the release, replacing notes typed there by hand. A test fails if the current version has no list.
- When he says "wrap up", follow `AGENTS.md` in the Dropbox folder.

## Commands
Run these from this folder, in a Python 3.13 virtual environment (`py -3.13 -m venv .venv`, then `.venv\Scripts\activate`). Activate it before building too: plain `python` is 3.10 on Arthur's normal PC, and `build.ps1` uses whichever `python` comes first.

| Task | Command |
|---|---|
| Set up | `python -m pip install -r requirements.txt pytest httpx` |
| Run from source | `python desktop.py` |
| Test | `python -m pytest -q` |
| Try iRacing features without iRacing | `python tools/replay_ibt.py "path\to\file.ibt"` |
| Build the exe | `powershell -ExecutionPolicy Bypass -File packaging\build.ps1` |

The build makes `dist\CarChief\CarChief.exe` and `dist\CarChief-Portable.zip`. It also starts the exe and checks that it answers.

**Never let Arthur keep his own copy in `dist`.** Every build empties that folder. His real copy is on the racing PC, and updating means quitting the app there and unzipping the new version over it.

If `python` opens the Microsoft Store, Python isn't really installed.

## Layout
- `desktop.py`: starts the server and the icon near the clock. Uses port 8095, or the next free one up to 8104.
- `app/main.py`: web server, database (SQLite), device pairing, export and import.
- `app/advisor.py`: turns "tight on entry" and similar into ranked changes and checks.
- `app/garage.py`: converts iRacing's garage numbers, spots changes, and handles `.sto` files.
- `app/iracing.py`: reads iRacing through pyirsdk. Read-only.
- `app/cars/arca.json`: all car knowledge. Python and JavaScript hold none of it.
- `app/static/`: the page. Plain JavaScript and CSS, no framework and no build step.
- `packaging/build.ps1` and `.github/workflows/build.yml`: every push to `main` or `master` builds, tests and publishes the zip on GitHub Releases, under the version in `app/__init__.py`. If `build.yml` is missing, see the roadmap.

## Rules that are easy to break
- **Security headers block inline styles and scripts.** Use classes. SVG attributes are fine.
- **`svg()` is for fixed drawings only.** Never pass it text a person typed.
- **The PC itself is trusted; other devices must pair** with a 6-digit code. Keep the `allowed` check on every route that reads or changes setups.
- **Keep the old internal names** `setup-helper.db`, `kind: "setup-helper"` and the health check's `setup-helper`. Existing data and shared files depend on them.
- **Mark every rule `"manual"` or `"general"`.** Only call it `manual` if iRacing's ARCA manual says it. The app shows this to the driver.
- **Actions with a negative phase weight** do the opposite in that part of the corner. They can break a tie but never cause a suggestion.
- **Write the app's words for a driver, briefly.** Don't copy text or drawings from other setup guides, such as Maconi Setup Shop.

## What iRacing's data really does
Checked against a real ARCA telemetry file (Daytona, December 22, 2026).
- Garage values arrive in metric, and lengths are whole millimeters. `same()` in `garage.py` compares in iRacing's units so a typed `-6 1/2"` isn't reported as a change. A toe change under 1 mm can't be seen.
- `SteeringRatio: 10:1` is read as the number 601, because YAML treats it as base 60. `show()` undoes that.
- Tire temps and wear only update when the crew takes them at a stop. Before that, they are left over from an earlier session.
- The pit crew can change left wedge, right wedge and tire pressures. There is no track bar adjustment.
- Programs can't change the garage or write `.sto` files, which are encrypted. "Put in iRacing" copies back a file iRacing saved itself.
- A fixed setup has no `.sto` file to copy.
- The road course rear sway bar has never been seen in real data, so it isn't mapped. The app lists any setting it doesn't recognize.

## Privacy
`.ibt` files list every driver in the session by name. Never put one in Git. `.gitignore` covers `*.ibt`, `*.sto` and `Data/`. `tests/garage_daytona.json` holds setup numbers only.
