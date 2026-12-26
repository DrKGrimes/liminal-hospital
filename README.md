# Liminal Hospital

A gently creepy first-person walking simulator set in an endless, procedurally
generated hospital. Built with Three.js — no build step. The building and every
sound are generated in code; the chairs, beds, trolleys, plants, mannequins and
the figure are modelled by Blender scripts, and the portraits and some posters are images.

You arrive outside at night that isn't night. The sliding doors are faulty.
Reception is unstaffed. The corridors go on.

## Playing

Serve the folder over HTTP and open it in a browser:

```sh
python3 serve.py
# then visit http://localhost:8742/
```

(Modules won't load from `file://` — it needs a local server.)

`serve.py` is Python's own web server with caching turned off. With a plain
`python3 -m http.server`, hard-refresh after changing any code.

| Control | Action |
|---|---|
| Click | enter / capture mouse |
| WASD | walk |
| Mouse (or arrow keys) | look |
| Shift | hurry |
| E | take an item |
| P | take a photograph (uses film; the print goes in your album) |
| O | look at your photographs, and download any you want |
| Esc | pause |

Progress is saved in your browser every few seconds, so refreshing or closing
the page brings you back to the same spot. "Begin again" on the title or pause
screen forgets that hospital and starts a new one.

### URL options
- `?seed=12345` — play a specific world (the seed is shown on the title screen)
- `?test` — auto-start without pointer lock (used for automated play-testing);
  progress isn't saved unless you add `&save`, and nothing stalks you unless
  you add `&dread`

## What's in there

- **Endless deterministic world** — an infinite grid of corridors, wards,
  offices, storage rooms and waiting bays, streamed in 48 m chunks. The same
  seed always produces the same hospital.
- **Depth zones** — concentric "wards" ringed by locked glass security doors.
  The bumper stripe on the walls changes colour as you go deeper. Staff
  keycards for each ring are hidden in rooms of the ring before it (at least
  one is always guaranteed to exist, somewhere you can reach).
- **Strange objects** — five lovecraftian relics on pedestals in distant
  rooms. Carrying them thickens the hum, darkens the fog, and eventually you
  start hearing whispers.
- **Anomalies** — rooms that are wrong in quiet ways: chair circles, walls of
  clocks all stopped at 3:33, audiences of chairs facing a single bed, rooms
  of identical plants, rooms containing only one shoe.
- **The camera** — film is limited, and more can be found. Prints don't always
  match what you saw: look closely at signs, clocks, corridors and
  anything that seems to be blank. Check the album now and then.
- **The figure** — at first it only crosses a distant junction. Go deeper, stay
  longer or carry more, and it takes an interest. Being caught isn't the end,
  but it costs you.
- **The dark** — corridors fade to black in the distance. Only a lit ward, a lit
  waiting bay or a vending machine shows from further off.
- **Mannequins** — perfectly still, whenever you are looking.
- **Atmosphere** — flickering fluorescents, signage that becomes less trustworthy with
  depth, and fully synthesized audio: mains hum, PA chimes, distant door
  slams, gurney rattles, and tannoy announcements that say nothing parseable.

## Code map

| File | What it does |
|---|---|
| `src/gen.js` | Pure deterministic layout logic — cell types, walls, doors, zones, item spawns |
| `src/world.js` | Chunk streaming, merged geometry, doors, pickups, room dressing |
| `src/props.js` | Procedural furniture, relics, signs, canvas textures |
| `src/models.js` | Loads the Blender models, near and far versions |
| `src/shade.js` | The figure: its smoke, its walk, the pool it stands in |
| `src/lightfield.js` | Which places are lit, and the darkness everywhere else |
| `src/player.js` | First-person controller and grid collision |
| `src/audio.js` | All-synthesized Web Audio engine |
| `src/ui.js` | DOM HUD: captions, prompts, inventory chips |
| `src/dread.js` | Pacing, what the figure does, moving mannequins, blackouts, being caught |
| `src/album.js` | The photo album: viewing, keeping and downloading prints |
| `src/notes.js` | The patient notes, which only the camera can read |
| `src/photo.js` | Film, what the camera sees, the sepia print |
| `src/main.js` | Renderer, light pool, flicker, waking up, saving, game loop |

## The Blender models

`tools/build_models.py` makes every model and writes `assets/models.bin`, which
the game loads. You only need Blender (5.2) to change them:

```sh
/Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup -P tools/build_models.py
```

To try one out without touching the game's file, add
`-- --only chair,bed --preview some/folder` for test pictures.

## Debugging

A debug API is exposed as `window.__game` (`state()`, `teleport(x,z)`,
`look(yaw,pitch)`, `press(code)`, `dread.force('hunt')`), which is how the game was play-tested.
