<p align="center">
  <img src="logo.png" alt="PCTX" width="440">
</p>

PCTX is a companion app for PCSX2. It keeps track of your PS2 games and makes it easy to add patches, cheats and HD texture packs to them, without digging through folders or renaming `.pnach` files by hand.

- **A setup guide that does the work for you**: the first time you open PCTX, it finds PCSX2 and your BIOS, asks where your games are, checks your controller and offers to set every game up. Then press **Play** and your games start in PCSX2 straight from PCTX.
- **Texture packs from MEGA and MediaFire, installed for you**: MEGA packs download and install straight from PCTX. MediaFire, which only gives files to a browser, opens in PCTX's own small download window: click MediaFire's download button and PCTX installs the pack as soon as it's done. No saving or unzipping by hand.

It runs on Windows. It doesn't come with any games, BIOS files or emulator code.

## Not affiliated with PCSX2

PCTX is not made by, affiliated with, or endorsed by the PCSX2 team. PCSX2 is their project and all credit for the emulator goes to them.

We just always found it a hassle to install cheats, hunt down the right fixes for a specific game and keep track of which patches go where. PCTX is our way of making that easier, or at least our best try at it.

## What you can do with it

Point it at the folder with your disc images and it builds a library with cover art. For each game you get a page showing how long you've played it, when you last played, and what's installed.

The Enhancements screen pulls together widescreen and no-interlacing patches, bug fixes, cheats and texture packs for that game. If you don't want to think about it, hit **Use recommended**. PCTX reads the CRC straight from your disc image, so what it installs matches your exact copy, and it switches everything on in PCSX2 so it actually works the next time you boot the game.

Press **Play** to start a game in PCSX2 straight from PCTX, in a window or fullscreen.

**Game Settings** covers what's worth changing per game: resolution, renderer, aspect ratio, filtering, blending, texture preloading, the emulation speed hacks (MTVU, EE cycle rate and skipping, fast disc loading) and which controller profile the game uses. Pick **Best quality**, **Balanced** or **Runs smoothly** and PCTX fills them in for your graphics card and what PCSX2's database says about the game. It can also create a standard gamepad profile if you don't have one.

Some things that save time across the whole library:

- **Set Up All Games** looks up every game at once and shows you a list of what it would install (patches, texture packs, cheats, settings for your PC) before doing anything. Nothing that's on gets switched off.
- **New games come ready**: when a scan finds new games, PCTX offers to set them up, or does it automatically if you'd like.
- **Check for Updates** finds newer patches, new cheats and changed texture-pack downloads for what you've installed. PCTX also checks quietly once a week.
- **Save backups**: each time you start a game, PCTX copies the memory cards and that game's save states first. Restoring one backs up what's there now, so it can be undone.
- **Shrink Disc Images** converts `.iso` and `.bin` files to CHD with MAME's `chdman`, checks each one, and only then moves the original to the Recycle Bin.
- **When PCSX2 crashes**, PCTX reads PCSX2's crash report and tells you what caused it: a ReShade add-on, ReShade itself, an overlay (Steam, NVIDIA, RivaTuner, Discord, OBS), the graphics driver or PCSX2. Then it offers fixes in one click, like starting that game without ReShade (nothing on disk changes), turning off just the add-on that crashed, or switching the game to another renderer. **Tools > Troubleshoot PCSX2** also lists everything hooked into PCSX2 on your PC.
- **What you already have is respected**: texture packs, cheats, patches and per-game settings already in PCSX2's folders are detected, kept, and never downloaded again unless you choose to replace them. If you have a game in two versions (say Europe and USA) and a pack for one of them, PCTX can share it with the other without copying it.
- **RetroAchievements**: add your username and web API key in Settings and each game's page shows its achievements and your progress.

You can also mark favorites, group games into your own collections, and search or sort the library.

Each game's page also shows how well it runs according to PCSX2's own game database, the fixes PCSX2 already applies for it, and any setting PCSX2 recommends for it.

## Where everything comes from

PCTX doesn't host anything itself. It pulls from these places and puts the results together for you:

- **Patches** (widescreen, no-interlacing, 60 FPS, bug fixes): PCSX2's official [patches repository](https://github.com/PCSX2/pcsx2_patches).
- **Cheats**: [GameHacking.org](https://gamehacking.org), the biggest PS2 code database, plus two community `.pnach` collections on GitHub and a built-in list. Duplicates are merged.
- **Texture packs**: the [PS2 texture pack catalog](https://ps2ktxpak.github.io/catalog/) (over a thousand packs), a hand-checked list, and searches on GitHub and the Internet Archive. Packs on GitHub, the Internet Archive, Google Drive, MEGA and Pixeldrain install in one go, including `.zip`, `.7z` and `.rar`. MediaFire, forum threads and similar pages go through PCTX's download window. Paid packs link to the creator's page.
- **AI upscaling** (optional): [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN-ncnn-vulkan), downloaded the first time you use it. See [below](#ai-upscaled-textures-optional).
- **Compatibility and known fixes**: PCSX2's game database (`GameIndex.yaml`).
- **Covers**: the [xlenore/ps2-covers](https://github.com/xlenore/ps2-covers) collection.
- **Achievements**: [RetroAchievements](https://retroachievements.org), with your own account and key.
- **CHD conversion**: `chdman` from [MAME](https://www.mamedev.org/release.html), which you download yourself.

Results are cached, so PCTX mostly goes online when it needs something new, plus a quiet weekly check for updates. It has no analytics or tracking, and it doesn't upload your games, saves or textures. To find things, it does send game titles or serials to the sites above, and your RetroAchievements username and key go to RetroAchievements if you add them.

## AI-upscaled textures (optional)

If nobody has made a texture pack for a game, PCTX can make one from the game's own textures. It runs [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN)'s ncnn-vulkan program, a separate open-source AI upscaler by Xintao Wang and contributors, with a model you pick in **Settings > AI texture upscaling**:

- **Sharp** ([4x-UltraSharp](https://openmodeldb.info/models/4x-UltraSharp) by Kim2091), the default: crisp edges and text, keeps the grain of surfaces.
- **Natural detail** (Remacri by Foolhardy): softer, adds believable fine detail.
- **Fast** (4xLSDIRCompactC3 by Phhofm): about five times faster, for games with tens of thousands of textures.
- **Cartoon** and **Smooth**: Real-ESRGAN's own models, for cel-shaded games and for very noisy textures.

The community models come from the [Upscayl](https://github.com/upscayl/upscayl) project's repositories. All credit goes to their authors, and each model keeps its own license.

You can also choose 4x or 2x output, an extra quality pass, and whether tiny textures are skipped.

It's off unless you ask for it:

1. Turn on **Dump textures while playing** in PCTX's Settings. This is a PCSX2 option that saves a game's original textures to your disk as you play. It's off by default, and it slows PCSX2 down, so turn it off again when you're done.
2. Play the game for a while. Only the textures PCSX2 saved can be upscaled.
3. Open **Enhancements > Texture Packs**, choose **AI upscale of your own dumped textures (Real-ESRGAN)** and hit **Apply**.

The first time you do this, PCTX downloads Real-ESRGAN (45 MB) from its GitHub releases page, plus the model you picked, and keeps them in `.pcsx2_manager_tools` in your user folder. Every download is a fixed version checked against a known SHA-256 hash. The upscaling runs on your own graphics card, and the results go in PCSX2's `textures/<serial>/replacements` folder. Your textures are never uploaded. If you play more and dump more textures, running it again only upscales the new ones.

**Use recommended** never picks this option. AI upscaling can also get text, faces and fine patterns wrong, so a pack made by hand will usually look better. To undo it, choose **Remove it** in the same tab.

## Classic and Big Picture

There are two ways to use it. Classic is a normal desktop window, laid out a lot like PCSX2's own game list. Big Picture is a fullscreen mode made for a controller and a TV, with an on-screen keyboard for search. Press **F11** to switch between them.

## Download

Grab the latest version from the [Releases](https://github.com/DahSidiAbdallah/PCTX/releases) page. You'll need 64-bit Windows 10 or 11 and PCSX2 already installed.

- `PCTX-<version>-Setup.exe` installs it for your user account. No admin rights needed.
- `PCTX-<version>-Windows-Portable.zip` is the portable version. Unzip it anywhere and run `PCTX.exe`; it keeps its settings in that folder.

Windows might show a SmartScreen warning the first time since the app isn't signed. Click **More info**, then **Run anyway**.

## First steps

The first time you open PCTX, a short setup guide finds PCSX2 and its BIOS, asks where your games are, checks your controller and offers to set every game up. You can run it again from **Help > Setup Guide**.

To do it by hand instead:

1. Go to **File > Settings** and set the PCSX2 program and data folder. PCTX usually finds both for you.
2. Use **File > Scan Folder** to add your games.
3. Pick a game, open **Enhancements**, choose what you want (or press **Use recommended**) and hit **Apply**. Then press **Play**.

## Running from source

You'll need Python 3.10 or newer.

```powershell
git clone https://github.com/DahSidiAbdallah/PCTX.git
cd PCTX
pip install -r requirements.txt
python main.py
```

## Found a bug or have a question?

If something doesn't work, please [open an issue](https://github.com/DahSidiAbdallah/PCTX/issues/new) and say what you did, what happened, and which PCTX and PCSX2 versions you use. For questions, ideas or just to share your setup, head to [Discussions](https://github.com/DahSidiAbdallah/PCTX/discussions).

## Contributing

Bug reports and pull requests are welcome. Have a look at [CONTRIBUTING.md](CONTRIBUTING.md) first.

## License

[MIT](LICENSE)
