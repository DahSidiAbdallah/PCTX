<p align="center">
  <img src="logo.png" alt="PCTX" width="440">
</p>

PCTX is a companion app for PCSX2. It keeps track of your PS2 games and makes it easy to add patches, cheats and HD texture packs to them, without digging through folders or renaming `.pnach` files by hand.

It runs on Windows. It doesn't come with any games, BIOS files or emulator code.

## Not affiliated with PCSX2

PCTX is not made by, affiliated with, or endorsed by the PCSX2 team. PCSX2 is their project and all credit for the emulator goes to them.

We just always found it a hassle to install cheats, hunt down the right fixes for a specific game and keep track of which patches go where. PCTX is our way of making that easier, or at least our best try at it.

## What you can do with it

Point it at the folder with your disc images and it builds a library with cover art. For each game you get a page showing how long you've played it, when you last played, and what's installed.

The Enhancements screen pulls together widescreen and no-interlacing patches, bug fixes, cheats and texture packs for that game. If you don't want to think about it, hit **Use recommended**. PCTX reads the CRC straight from your disc image, so what it installs matches your exact copy, and it switches everything on in PCSX2 so it actually works the next time you boot the game.

You can also set graphics options per game (resolution, renderer, aspect ratio, filtering and a few more), mark favorites, group games into your own collections, and search or sort the library.

There are two ways to use it. Classic is a normal desktop window, laid out a lot like PCSX2's own game list. Big Picture is a fullscreen mode made for a controller and a TV, with an on-screen keyboard for search. Press **F11** to switch between them.

## Download

Grab the latest version from the [Releases](https://github.com/DahSidiAbdallah/PCTX/releases) page. You'll need 64-bit Windows 10 or 11 and PCSX2 already installed.

- `PCTX-<version>-Setup.exe` installs it for your user account. No admin rights needed.
- `PCTX-<version>-Windows-Portable.zip` is the portable version. Unzip it anywhere and run `PCTX.exe`; it keeps its settings in that folder.

Windows might show a SmartScreen warning the first time since the app isn't signed. Click **More info**, then **Run anyway**.

## First steps

1. Go to **File > Settings** and set your PCSX2 data folder. The **Detect** button usually finds it for you.
2. Use **File > Scan Folder** to add your games.
3. Pick a game, open **Enhancements**, choose what you want (or press **Use recommended**) and hit **Apply**.

## Running from source

You'll need Python 3.10 or newer.

```powershell
git clone https://github.com/DahSidiAbdallah/PCTX.git
cd PCTX
pip install -r requirements.txt
python main.py
```

## Contributing

Bug reports and pull requests are welcome. Have a look at [CONTRIBUTING.md](CONTRIBUTING.md) first.

## License

[MIT](LICENSE)
