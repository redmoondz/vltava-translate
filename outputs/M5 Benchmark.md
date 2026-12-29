# Czech translation on an Apple M5

**Recommendation.** Start with direct OPUS-MT locally for Russian. It took less time, memory and process energy than the two-stage Argos route on this sample. For English, Argos was faster and lighter. The installed helper uses direct OPUS-MT for both languages for consistency. No Azure service was used in the measurements.

## Measurements

Apple M5, 16 GiB, macOS 27.3. CTranslate2 4.9.5, INT8 CPU, two intra-op threads and greedy decoding. Each route ran in a separate Python 3.13 process. Five short strings were used for calibration. The main workload was 15 Czech snippets with 737 source characters in total. It combined short public labels with constructed shopping, transport and administrative examples inspired by [Alza](https://www.alza.cz/levne-macbook-air/18900519.htm), [PID](https://pid.cz/jizdne-a-tarif/) and [gov.cz](https://portal.gov.cz/sluzby-vs/ohlaseni-zmeny-mista-trvaleho-pobytu-S605). This was a small workload, not three complete websites.

| Route | First batch incl. load | Warm batch | CPU time | Peak RSS | Process energy |
|---|---:|---:|---:|---:|---:|
| Argos CS to EN | 334 ms | 166 ms | 351 ms | 231 MiB | 1.97 J |
| Direct OPUS CS to EN | 575 ms | 421 ms | 867 ms | 449 MiB | 5.52 J |
| Argos CS via EN to RU | 918 ms | 665 ms | 1,381 ms | 551 MiB | 8.29 J |
| Direct OPUS CS to RU | 643 ms | 477 ms | 986 ms | 460 MiB | 5.98 J |

Warm time, CPU time and process energy are medians over five repeats of the same input without translation caching. First batch includes engine imports and model load, excluding interpreter startup. Peak RSS covers the test process including libraries. CPU time is summed across threads. Energy is the change in Darwin's proc_pid_rusage v6 ri_energy_nj counter, divided by one billion. This excludes the display, Safari, radio and most system overhead. The readings cannot establish whole-device battery life or a percentage drain. There was no controlled battery rundown.

With the actual loopback helper on the same Russian sample, two startup checks took 0.65 and 1.13 seconds. Repeats took 0.52 and 0.54 seconds. After 23 seconds without new requests the translation process was gone. The helper used about 18 MiB RSS on that run. Quitting the launcher releases the helper too.

## Meaning and safety

- The direct model correctly identified a five-item stock label. The smaller model rendered it as storage.
- The direct Russian route changed a currency in a discount example to rubles. The helper left that sentence in Czech when the same input was replayed through its number and currency guard.
- A fare label was interpreted as a tour. One direct translation also confused an ID card with a passport. Numeric checks cannot detect these errors.
- Both routes kept a negative statement about submitting an application electronically. This small sample does not establish a general quality ranking.

## Browser verification

WebKit 27.2 ran the script against the real local service through a test replacement for the Userscripts transport. Desktop and mobile widths, light and dark modes, dynamic content, opt-in, switching, errors and restoration were tested. Three further live-page checks verified that Russian text appeared on the first screen and that restoration worked on each public site. The Userscripts extension itself, Safari permissions and Azure F0 need separate verification on the installed Mac. Azure request formatting, error handling and quota handling were tested with simulated responses.

## Repeating a test

From the repository root, pipe a UTF-8 JSON array of Czech strings to `uv run python measure.py opus ru 5`. Change opus to argos or ru to en to switch routes. The input and outputs are not logged. Keep the sample private. Counters vary with background activity, model caching and thermal state.
