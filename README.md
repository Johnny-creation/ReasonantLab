<p align="center">
  <img src="docs/media/resonantlab.svg" width="100%" alt="ReasonantLab"><br>
  <img src="docs/media/concert.jpg" width="100%" alt="A robot ensemble on a simulated concert stage">
</p>

<p align="center"><b>A library of physically modeled instruments for robotic performance</b></p>

<p align="center"><a href="#instrument-library">Instrument library</a> &nbsp;·&nbsp; <a href="#quick-start">Quick start</a> &nbsp;·&nbsp; <a href="README.zh-CN.md">中文</a></p>

## From motion to sound

Plucking, bowing, striking and blowing all transfer energy to an instrument. ReasonantLab uses contact forces from a robot’s movements or changes in airflow to model how strings, membranes, bars and air columns vibrate and produce sound.

Changing the point of contact, applied force or air speed shapes the attack and timbre. Dimensions, materials and tension influence pitch. Resonance brings out particular frequencies, and damping affects how long a note rings out.

<p align="center">
<a href="catalog/violin/README.md" title="Violin · Instrument details"><picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/media/octet/violin.jpg"><img src="docs/media/octet/violin.gif" width="24%" alt="Violin"></picture></a>
<a href="catalog/viola/README.md" title="Viola · Instrument details"><picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/media/octet/viola.jpg"><img src="docs/media/octet/viola.gif" width="24%" alt="Viola"></picture></a>
<a href="catalog/cello/README.md" title="Cello · Instrument details"><picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/media/octet/cello.jpg"><img src="docs/media/octet/cello.gif" width="24%" alt="Cello"></picture></a>
<a href="catalog/harp/README.md" title="Harp · Instrument details"><picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/media/octet/harp.jpg"><img src="docs/media/octet/harp.gif" width="24%" alt="Harp"></picture></a><br>
<a href="catalog/classical_guitar/README.md" title="Classical guitar · Instrument details"><picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/media/octet/guitar.jpg"><img src="docs/media/octet/guitar.gif" width="24%" alt="Classical guitar"></picture></a>
<a href="catalog/electric_bass/README.md" title="Electric bass · Instrument details"><picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/media/octet/bass.jpg"><img src="docs/media/octet/bass.gif" width="24%" alt="Electric bass"></picture></a>
<a href="catalog/marimba/README.md" title="Marimba · Instrument details"><picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/media/octet/marimba.jpg"><img src="docs/media/octet/marimba.gif" width="24%" alt="Marimba"></picture></a>
<a href="catalog/grand_piano/README.md" title="Grand piano · Instrument details"><picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/media/octet/piano.jpg"><img src="docs/media/octet/piano.gif" width="24%" alt="Grand piano"></picture></a>
</p>

## Instrument library

The library contains **72 instruments across seven families**. Each instrument loads independently from a `.usdz` file containing its geometry, materials and collision shapes. The G1 and H2 robots use `.urdf` files to describe their links and joints.

<p align="center">
<a href="catalog/README.md"><picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/media/instruments.png">
  <img src="docs/media/instruments.gif" width="100%" alt="72 instruments in rotation. Open the instrument catalog.">
</picture></a>
</p>

| Family | Instruments | Examples |
| :--- | ---: | :--- |
| [Bowed strings](catalog/families/bowed.md) | 8 | Violin, cello, erhu |
| [Plucked and struck strings](catalog/families/plucked.md) | 12 | Classical guitar, pipa, harp |
| [Keyboards and free reeds](catalog/families/keys.md) | 8 | Grand piano, accordion, harmonica |
| [Winds](catalog/families/winds.md) | 16 | Flute, clarinet, hulusi |
| [Brass](catalog/families/brass.md) | 4 | Trumpet, horn, trombone |
| [Drums and percussion](catalog/families/percussion.md) | 17 | Timpani, cymbals, triangle |
| [Bars and bells](catalog/families/bars.md) | 7 | Marimba, vibraphone, tubular bells |

For manual controls and alternate views, open `catalog/gallery.html` in a local checkout.

## Quick start

Run the string and impact experiments on a CPU with Python 3.12. No Isaac Sim installation is required.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python scripts/experiment.py all
python scripts/experiment.py all --check-only
```
