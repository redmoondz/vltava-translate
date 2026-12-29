# Vltava Translate on an Apple M5

**For everyday Russian translation, use Azure with OPUS-MT as the local backup.** Azure had the lowest median Russian latency and the lowest CPU time on this Mac for both targets. Argos was fastest for English in the repeated benchmark. The local helper uses direct OPUS for both targets and releases its model worker after 20 idle seconds.

## Same 15 inputs on all three engines

The sample contained 737 Czech characters. Five examples each covered shopping, transport and public services. It mixed short public labels with constructed examples. Each engine translated the identical input separately into Russian and English. The first call and five subsequent calls used no translation cache. All six responses agreed within each engine and language.

| Target | Engine | First batch | Median repeat | Median CPU time | Peak process RSS | Median process energy |
|---|---|---:|---:|---:|---:|---:|
| Russian | Azure EU | 308 ms | **343 ms** | 4.34 ms | 37.2 MiB | 0.00153 J |
| Russian | OPUS direct | 648 ms | 471 ms | 967 ms | 462.8 MiB | 5.95 J |
| Russian | Argos via English | 1,066 ms | 655 ms | 1,366 ms | 547.8 MiB | 7.95 J |
| English | Azure EU | 228 ms | 233 ms | 1.82 ms | 36.9 MiB | 0.00717 J |
| English | OPUS direct | 596 ms | 427 ms | 881 ms | 450.8 MiB | 5.41 J |
| English | Argos direct | 326 ms | **167 ms** | 350 ms | 231.5 MiB | 2.01 J |

Hardware was an Apple M5 with 16 GiB on macOS 27.3. Each row used a fresh Python 3.13 process. Local tests used CTranslate2 4.9.5, INT8 CPU inference, two intra-op threads and greedy decoding. The first batch includes local model imports and loading or the Azure HTTPS round trip. Interpreter startup is excluded. The Azure client was already imported and configured before the first timed translation. A separate five-item calibration before the main run took 1.25 seconds for 207 characters. Network latency varies.

CPU sums thread time. Peak resident memory includes libraries and measurement tools. Energy comes from Darwin's proc_pid_rusage v6 ri_energy_nj counter. The very small Azure readings cover only the client process and are sensitive to noise. The display, radio, browser, other processes and Microsoft's computers are outside these measurements. No battery rundown was performed.

## Live pages

WebKit used fresh 1280 × 780 contexts with a test adapter for the Userscripts transport. Each site contributed its first visible translation batch, including nearby text and navigation. Each batch was passed unchanged to all three engines in both languages. These single observations include local model loading. The Azure client stayed resident. They measure translation time only. Page loading, test automation and browser rendering are excluded.

| Page | Fragments | Characters | RU Azure / OPUS / Argos | EN Azure / OPUS / Argos |
|---|---:|---:|---:|---:|
| [Alza](https://www.alza.cz/levne-macbook-air/18900519.htm) | 24 | 276 | 221 / 450 / 534 ms | 178 / 362 / 239 ms |
| [PID](https://pid.cz/jizdne-a-tarif/) | 24 | 593 | 459 / 867 / 1,110 ms | 396 / 742 / 392 ms |
| [gov.cz](https://portal.gov.cz/sluzby-vs/ohlaseni-zmeny-mista-trvaleho-pobytu-S605) | 13 | 482 | 511 / 861 / 1,097 ms | 293 / 712 / 389 ms |

All three pages showed Russian text from the real Azure endpoint and restored the original. Separate checks passed with the real local helper on each site. No live fragment triggered the numerical guard. This check covers 61 fragments, not the full pages. The installed Safari extension and its site permissions were outside the WebKit test.

## Translation quality

A manual review of the fixed sample found these differences.

- **Shopping.** OPUS and Azure understood a five-item stock label. Argos interpreted it as storage. All three Russian routes turned a trade-in condition into buying old equipment. OPUS changed Czech crowns to rubles as well, so the helper kept that sentence in Czech.
- **Transport.** Azure recognized a single fare. OPUS Russian turned it into a tour. Azure Russian lost the explicit meaning of free travel for eligible children. The local engines preserved that condition.
- **Public services.** Azure and Argos Russian retained the distinction between an ID card and a passport. OPUS repeated passport twice. Azure added an unsupported event as the starting point for a 30-day deadline in both languages.
- Check prices, eligibility, deadlines and documents in the original. The numerical guard cannot detect a change in meaning if the numbers stay the same. This small sample does not establish a general accuracy ranking.

## Azure usage and recovery

Microsoft returned 12,525 metered characters across 24 successful requests. This includes 207 for calibration, 8,844 for the repeated batches, 737 for a separate review, 2,702 for the live pages and 35 for two recovery checks with translations. The total is 0.62625% of the [monthly F0 allowance](https://azure.microsoft.com/en-us/pricing/details/translator/), with zero marginal cost on F0. The API key alone does not confirm the subscription's pricing tier or remaining balance.

The recovery exercise simulated only the initial [free-quota error](https://learn.microsoft.com/en-us/azure/ai-services/translator/text-translation/reference/status-response-codes). WebKit selected the real OPUS worker, then the real helper checked Azure using a fixed three-character word. Manual recovery was exercised in Russian. Simulating the passage of 24 hours also verified automatic recovery in English. Both routes used live Azure translations after recovery. No monthly quota was intentionally exhausted.

## Repeating a local measurement

Pipe a UTF-8 JSON array of Czech strings to `uv run python measure.py opus ru 5` from the repository root. Change `opus` to `argos` or `ru` to `en` for the other routes. The public-page check `uv run pytest tests/live_sites.py` uses local translation only. Benchmark logs retain hashes and numerical measurements only. The sample and page text are not saved.
