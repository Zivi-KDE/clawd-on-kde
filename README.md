# Clawd on KDE

A desktop companion for [Claude Code](https://claude.com/claude-code) on KDE Plasma (Wayland). Clawd stands on top of
your windows, acts out what Claude is doing, and leaves when you quit `claude`.

![Clawd shows up when claude starts, thinks about the prompt, edits code, works with two helpers, cheers at passing tests, launches a rocket for git push and lifts a trophy at the end](docs/preview.webp)

<sub>Clawd is drawn by the overlay itself. The terminal is a mock-up.</sub>

> Unofficial fan project. Not made, endorsed or supported by Anthropic. Clawd and the Claude logo belong to Anthropic.

## Features

- **Follows Claude Code.** Hooks tell him when Claude thinks, edits, runs a command, needs you or is done. There are 66
  animations, all of them in the right-click menu too.
- **Smooth on any monitor.** Movements and transitions follow the refresh rate of the screen he is on, measured at 100 fps
  on a 100 Hz monitor. Above 175 Hz he draws every second or third frame.
- **Sharp at any size.** He is drawn from shapes, not scaled images. Scroll to zoom from tiny up to the full height of your
  screen.
- **Never leaves the screen.** At any size he stops exactly at the edge: 0 px over, 0 px gap, in every corner. That holds
  for fractional scaling too, and when you change the resolution or plug in a monitor while he is there.
- **Easy on the battery.** Standing around takes 1 to 2 % of one CPU core. While the screen is off or locked, or a
  fullscreen window covers him, he draws nothing at all. On battery he halves his frame rate, and **Save power** in his menu
  does that all the time.
- **Remembers his place.** Size and position are kept, the position separately for each monitor.
- **Stays out of the way.** Clicks next to him reach the window below. He takes no keyboard focus and no taskbar entry.
- **Comes and goes with `claude`.** He leaves when Claude Code exits, crashes or its terminal is closed.

![24 of his animations, among them thinking, editing code, tests passing, git push, fishing while waiting and sleeping](docs/scenes.webp)

## Requirements

- KDE Plasma on Wayland: version 6, or 5.27
- Claude Code 2.1.335 or newer
- Python 3.11 or newer, or [uv](https://docs.astral.sh/uv/), which brings its own
- An x86_64 or arm64 computer

Tested with KWin 5.27, 6.3 and 6.8, the installer with bash, zsh and fish on Arch, Bazzite, Debian, Fedora, openSUSE and
Ubuntu. If something is missing, it says so before it changes anything. PyQt6 and numpy go into a virtual environment of
their own.

## Install

```bash
git clone https://github.com/Zivi-KDE/clawd-on-kde.git
cd clawd-on-kde
./install.sh
```

Then open a new terminal and run `claude`. No root needed.

<details>
<summary><b>What the installer changes</b></summary>
<br>

| What | Where |
| --- | --- |
| The app with its virtual environment | `~/.local/share/clawd-overlay` |
| The commands `clawd-overlay` and `claude-with-clawd` | `~/.local/bin` |
| A menu entry | `~/.local/share/applications` |
| Ten hooks. Your own hooks and settings stay, and a backup is saved next to the file | `~/.claude/settings.json`, or in `$CLAUDE_CONFIG_DIR` |
| An alias, so that `claude` brings Clawd along. An alias of your own stays, then you are told what to do | `~/.bashrc`, `~/.zshrc` or `~/.config/fish/conf.d/clawd-overlay.fish`, for the shells you use |

`--no-hooks` and `--no-alias` skip the last two. In other shells, let `claude` run `~/.local/bin/claude-with-clawd`
yourself.

</details>

**Update:** `git pull && ./install.sh` (keeps his size and place)

**Uninstall:** `./install.sh --uninstall`

## Controls

| You | Clawd |
| --- | --- |
| Drag | Moves, to other monitors too. Close to an edge he snaps to it |
| Scroll | Grows or shrinks |
| Right-click | Opens his menu: sizes, saving power, all animations, quit |
| Click, double-click, five quick clicks | Waves, sends hearts, gets dizzy |

`clawd-overlay` starts him without Claude Code.

## What he reacts to

| When | Clawd |
| --- | --- |
| A session starts | Shows up in one of nine ways |
| You send a prompt | Thinks it over |
| Claude edits, reads, runs a command or browses the web | Works at his computer, with a screen to match |
| Subagents work | Is joined by two helpers with laptops |
| Claude has a question or needs permission | Shows a question mark |
| Tests pass, or a tool succeeds after more than a minute | Gets a green check mark |
| `git push`, `gh pr create`, `npm publish` and the like succeed | Launches a rocket |
| A tool fails | Gets a red cross |
| The conversation is compacted | Jumps on his laptop until it fits |
| Claude is done | Hops or dances. After a minute of work he lifts a trophy, after four there is confetti |
| You hit the usage limit, or the API is unreachable | Has a cocoa, or looks for a signal |
| Something takes long | Turns an hourglass or goes fishing |
| Nothing happens | Finds something to do, and falls asleep after five minutes |

## How it works

Claude Code calls `hook.py` on each event. The script picks a scene and writes its name to a small file in
`$XDG_RUNTIME_DIR/clawd-overlay`, and `overlay.py` notices right away.

Wayland does not let a window choose its own position. So the overlay is one transparent, click-through surface the size of
the screen, and Clawd moves around on it. A short KWin script puts that surface in place and keeps it on top. It is
unloaded right away and changes no settings.

**Privacy:** Everything stays on your computer, the overlay has no network code. The hook sees what Claude Code passes to
every hook, and looks at the event, the tool's name and the Bash command to recognise tests and pushes. It saves only the
scene, the event, the session ID and the time.

## Good to know

- **KDE Plasma on Wayland only.** In an X11 session he does not start. On other desktops he may not stay on top or end up
  in the wrong place.
- **The menu is in English or German,** depending on your system language. The code comments are in German.
- **There is one Clawd at a time.** With several sessions he shows whatever happened last, and leaves with the session
  that brought him.
- **He needs some CPU when Claude works.** At size 500 in his menu it is 6 to 9 % of one core, at full screen height 20 to
  30 % (3440×1440). On a slow computer he draws fewer frames instead of taking more. Memory: about 120 MB, more on 4K.
- **He is missing?** Look into `$XDG_RUNTIME_DIR/clawd-overlay/overlay.log`. After a system upgrade that brought a new
  Python, run `./install.sh` again.

## Make your own animation

See [tools/README.md](tools/README.md).

## Credits and license

- The drawing code in `tools/busy-clawd` and most of the animations come from
  [busy-clawd](https://github.com/samyin999/busy-clawd) by samyin999 (MIT), which puts a small Clawd right on Claude
  Code's message box.
- [PyQt6](https://www.riverbankcomputing.com/software/pyqt/) (GPL v3) and [NumPy](https://numpy.org) (BSD) are installed
  separately and are not part of this repository.

Released under the [MIT license](LICENSE).
