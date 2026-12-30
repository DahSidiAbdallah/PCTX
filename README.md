<p align="center"><img src="logo.png" width="420" alt="PCTX"></p>

<p align="center"><b>Patches, cheats and HD texture packs for your PS2 games, matched to your disc and switched on in PCSX2 for you.</b></p>

<p align="center">
<a href="https://pctx.netlify.app/"><b>Website</b></a> |
<a href="https://github.com/DahSidiAbdallah/PCTX/releases/latest"><b>Download</b></a> |
<a href="https://github.com/DahSidiAbdallah/PCTX/discussions"><b>Discussions</b></a> |
<a href="#features">Features</a> |
<a href="#install">Install</a> |
<a href="#ai-upscaling-optional">AI upscaling</a> |
<a href="#faq">FAQ</a> |
<a href="#known-issues">Help</a> |
<a href="#contributing">Contributing</a> |
<a href="#credits">License + Credits</a>
</p>

PCTX is a free Windows companion app for [PCSX2](https://pcsx2.net), the PlayStation 2 emulator. It keeps track of your PS2 games and adds patches, cheats and HD texture packs to them, so you don't have to dig through folders or rename `.pnach` files by hand.

It was always a hassle to install cheats, hunt down the right fix for one game and remember which patch goes where. PCTX is a way of making that easier.

**Don't want to pick things one by one?** Press **Use recommended** on a game. It chooses the safe improvements for your disc, like widescreen, no-interlacing and bug fixes, plus a texture pack if there's a good match. It never picks cheats.

PCSX2 is what runs your games, and all credit for the emulator goes to the PCSX2 team. You can see PCTX in action on [the website](https://pctx.netlify.app/).

> [!IMPORTANT]
> PCTX **does not include any games, BIOS files or emulator code**. You need PCSX2, your own BIOS and your own games.

> [!NOTE]
> PCTX is not made by, affiliated with or endorsed by the PCSX2 team.

## Features

### For each game

**Patches and cheats**
- Widescreen, no-interlacing, 60 FPS and bug fix patches from PCSX2's official collection
- Cheats from GameHacking.org, two community collections and a built-in list, with duplicates merged
- The CRC is read straight from your `.iso`, `.bin` or `.cso` file, so what gets installed matches your exact copy
- Everything you choose is switched on in PCSX2 too, so it works the next time you start the game

**Texture packs**
- Over a thousand packs from the PS2 texture pack catalog, a hand-checked list, and searches on GitHub and the Internet Archive
- Packs on GitHub, the Internet Archive, Google Drive, MEGA and Pixeldrain download and install in one go (`.zip`, `.7z` and `.rar`)
- MediaFire, forum threads and similar pages open in a small PCTX window. Click the site's own download button and PCTX installs the pack when it's done
- Paid packs link to the creator's page
- One pack can be shared between two versions of a game, such as Europe and USA, without copying it

**Game Settings**
- Resolution, renderer, aspect ratio, filtering, blending, texture preloading, speed hacks and controller profile, for one game at a time
- **Best quality**, **Balanced** or **Runs smoothly** fills them in for your graphics card and what PCSX2's database says about the game
- PCTX can make a standard gamepad profile if you don't have one

**Game page**
- Cover art, play time, when you last played and what's installed
- How well the game runs according to PCSX2's database, the fixes PCSX2 already applies and any setting it recommends
- Your [RetroAchievements](https://retroachievements.org) progress, once you add your username and web API key

### For your whole library

**Setup and updates**
- A setup guide that finds PCSX2 and your BIOS, asks where your games are and checks your controller
- **Set Up All Games** shows you a list of what it would install before it does anything, and nothing that's already on gets switched off
- New games can be set up when a scan finds them, either after asking you or automatically
- **Check for Updates** finds newer patches, new cheats and changed texture packs. PCTX also checks quietly once a week

**Looking after your files**
- Memory cards and that game's save states are backed up each time you start a game. The newest five are kept, and restoring one can be undone. You can turn this off in Settings
- Texture packs, cheats, patches and settings you already have in PCSX2 are found and kept, unless you choose to replace them
- **Shrink Disc Images** turns `.iso` and `.bin` files into CHD with MAME's `chdman`, and checks each one before the original goes to the Recycle Bin
- **Storage** shows how much space each game's texture packs, texture dumps, save states and backups take. Dumps you've already upscaled can go to the Recycle Bin in one click

**Saves**
- **Save Manager** lists the saves on each memory card by game
- Export saves as `.psu` files, or import `.psu` saves you downloaded
- Copy saves from one card to another, delete them, or bring back a single save from a backup without touching the rest of the card
- PCTX keeps a copy of a card before it changes anything on it

**When PCSX2 crashes**
- PCTX reads the crash report and tells you the likely cause: ReShade or one of its add-ons, an overlay (Steam, NVIDIA, RivaTuner, Discord, OBS), the graphics driver or PCSX2 itself
- Then it offers a fix in one click, like starting that game without ReShade, turning off just the add-on that crashed, or switching the game to another renderer
- **Tools > Troubleshoot PCSX2** lists everything hooked into PCSX2 on your PC

**Playing and browsing**
- **Play** starts a game in PCSX2 from PCTX, in a window or fullscreen
- Games on more than one disc show up once. Press Play and pick the disc. If the game asks for the next disc while you play, PCTX copies its path and shows you where to load it in PCSX2
- **Add Games to Steam** puts your games in Steam as non-Steam games with their covers, each one starting PCSX2 straight into the game. Handy with Steam Big Picture and a controller
- Favorites, your own collections, search and sorting

### Classic or Big Picture

- **Classic** is a normal desktop window, laid out a lot like PCSX2's own game list.
- **Big Picture** is fullscreen and made for a controller and a TV, with an on-screen keyboard for search.

Press **F11** to switch between them.

## AI upscaling (optional)

If nobody has made a texture pack for a game, PCTX can make one from the game's own textures with [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN), a separate open-source AI upscaler by Xintao Wang and contributors. **It's off unless you ask for it**, and **Use recommended** never picks it.

**To use it:**

1. Turn on **Dump textures while playing** in PCTX's Settings. PCSX2 then saves the game's textures to your disk as you play. This slows PCSX2 down, so turn it off again when you're done.
2. Play for a while. Only the textures PCSX2 saved can be upscaled.
3. Open **Enhancements > Texture Packs**, choose **AI upscale of your own dumped textures** and press **Apply**.

**To undo it:** choose **Remove it** in the same tab.

You can pick the model in **Settings > AI texture upscaling**:

| Model | Good for |
|---|---|
| **Sharp** (default): [4x-UltraSharp](https://openmodeldb.info/models/4x-UltraSharp) by Kim2091 | Crisp edges and text, keeps the grain of surfaces |
| **Natural detail**: Remacri by Foolhardy | Softer, with believable fine detail |
| **Fast**: 4xLSDIRCompactC3 by Phhofm | Games with tens of thousands of textures, about five times faster |
| **Cartoon** and **Smooth**: Real-ESRGAN's own models | Cel-shaded games, and very noisy textures |

You can also choose 4x or 2x, an extra quality pass, and whether tiny textures are skipped.

The first time, PCTX downloads Real-ESRGAN (45 MB) and the model you picked into `.pcsx2_manager_tools` in your user folder. Each download is a fixed version, checked against a known SHA-256 hash. The upscaling runs on your own graphics card and your textures are never uploaded. The results go in PCSX2's `textures/<serial>/replacements` folder, and running it again only does the new ones.

AI upscaling can get text, faces and fine patterns wrong, so a pack made by hand will usually look better.

> [!NOTE]
> Ready-made packs are separate from this. Most packs in the catalog are marked as AI upscales, and **Use recommended** can pick one of those. If you don't want it, choose **Leave it as it is** in the **Texture Packs** tab before you press **Apply**.

## Install

You need:

- Windows 10 or 11 (64-bit)
- [PCSX2](https://pcsx2.net/downloads/), already installed
- Your own BIOS and games

Then:

1. Download PCTX from the [releases page](https://github.com/DahSidiAbdallah/PCTX/releases/latest):
   - `PCTX-<version>-Setup.exe` installs it for your user account. No admin rights needed.
   - `PCTX-<version>-Windows-Portable.zip` is the portable version. Unzip it anywhere and run `PCTX.exe`. It keeps its settings in that folder.
2. If Windows shows a SmartScreen warning, click **More info**, then **Run anyway**. It appears because the app isn't signed.
3. Follow the setup guide. You can run it again from **Help > Setup Guide**.
4. Pick a game, open **Enhancements**, press **Use recommended** or choose what you want, and press **Apply**. Then press **Play**.

To update, run the new installer over the old one. Your library and settings are kept.

**Prefer to set it up by hand?** Set the PCSX2 program and data folder in **File > Settings**, then add your games with **File > Scan Folder**.

## FAQ

- **What does PCTX send online?** Game titles or serials, to the sites in the [credits](#credits), so it can find things. If you add RetroAchievements, your username and key go to them. It never uploads your games, saves or textures, and it has no analytics or tracking.
- **How often does it go online?** Mostly when it needs something new, because results are cached. It also makes a quiet weekly check for patch and texture updates, and a daily check on GitHub for a newer version of PCTX. PCTX tells you about a new version but never downloads it by itself, and you can turn that check off in Settings.
- **Does PCTX host any of this itself?** No. It finds things on other people's sites and puts the results together for you.
- **Does it change my disc images?** Only if you use **Shrink Disc Images**. You need `chdman` for that, which you download yourself with [MAME](https://www.mamedev.org/release.html).

## Known issues

- **CHD files:** PCTX can't read the CRC from a CHD, so it looks the game up in a database instead. That can miss.
- **Some games have nothing:** PCTX only finds patches, cheats and packs that people have already made.
- **Patches and cheats are made for one version of a disc.** What exists for the European version may not exist for the American one.
- **Texture packs are hosted by other people,** so a link can stop working.

Found a bug? The easiest way to report it is **Help > Report a Problem** in PCTX. It puts together the details that help find the cause (versions, how PCTX last started PCSX2, how PCSX2 closed, the end of its log) with your name and user folder left out, and opens a GitHub issue with it filled in. You can also [open an issue](https://github.com/DahSidiAbdallah/PCTX/issues/new) yourself and say what you did, what happened, and which PCTX and PCSX2 versions you use. For questions, ideas or just to share your setup, head to [Discussions](https://github.com/DahSidiAbdallah/PCTX/discussions).

## Running from source

You need Python 3.10 or newer.

```powershell
git clone https://github.com/DahSidiAbdallah/PCTX.git
cd PCTX
pip install -r requirements.txt
python main.py
```

## Contributing

Bug reports, fixes and new texture sources are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) to get started.

## Legal

This is a fan project. It is not affiliated with or endorsed by the PCSX2 team or Sony, and it contains no games, BIOS files or emulator code. PlayStation 2 is a trademark of Sony Interactive Entertainment.

## Credits

- [PCSX2](https://github.com/PCSX2/pcsx2) by the PCSX2 team, the emulator that runs every game here, and its game database (`GameIndex.yaml`) for compatibility and known fixes.
- [PCSX2 patches](https://github.com/PCSX2/pcsx2_patches) and everyone who writes them.
- [GameHacking.org](https://gamehacking.org), and the cheat collections by [xs1l3n7x](https://github.com/xs1l3n7x/pcsx2_cheats_collection) and [complicatiion](https://github.com/complicatiion/pcsx2_europe_cheats_collection).
- The [PS2 texture pack catalog](https://ps2ktxpak.github.io/catalog/) and every creator listed in it, and the packs on PCTX's hand-checked list by [NathanHigley](https://github.com/NathanHigley/MGS2-HD-UI), [BMT619](https://github.com/BMT619/Speed-Racer-PCSX2-HD-Texture-Pack), [eternights](https://github.com/eternights/XboxTexturePack.TheWarriors) and [ASI-Factory](https://github.com/ASI-Factory/GTA-VCS-Texture-Pack-PS2).
- [xlenore/ps2-covers](https://github.com/xlenore/ps2-covers) for the cover art.
- [PSXDataCenter](https://psxdatacenter.com) for game titles and disc codes.
- [RetroAchievements](https://retroachievements.org) for achievements.
- [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN-ncnn-vulkan) by Xintao Wang and contributors, for the optional AI upscaling. The models by Kim2091, Foolhardy and Phhofm come from the [Upscayl](https://github.com/upscayl/upscayl) project's repositories, and each keeps its own license.
- `chdman` from [MAME](https://www.mamedev.org), for shrinking disc images.

## License

[MIT](LICENSE)
