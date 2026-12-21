# STAVA Player 2.0.0 – audit de performanță

## Măsurători locale

Windows, Python 3.14, SQLite temporar, 30.000 de piese sintetice. Mediana a șapte execuții după o încălzire. Comanda din rădăcina proiectului este `python -m tools.benchmark_player`. Pentru comparație, se poate rula același script cu sursele de la commitul aa361a1.

| Operație | 1.10.0 | 2.0.0 |
| --- | ---: | ---: |
| Citire metadate pentru coadă cu cache Python gol | 189,235 ms | 93,633 ms |
| Statistici, 5% dintre piese ascultate | 27,063 ms | 13,403 ms |
| Căutare fără rezultate | 5,021 ms | 5,078 ms |
| 1.000 de sincronizări la finalul a 500 de versuri | 27,731 ms | 0,277 ms |

Timpii exclud desenarea interfeței. Căutarea a rămas în jur de 5 ms. Câștigul la statistici depinde de proporția pieselor ascultate. Coada folosește până la 400 de căi per interogare și păstrează ordinea, duplicatele și recuperarea metadatelor lipsă. Crearea rândurilor cozii rămâne sincronă pentru a permite reordonarea listei complete.

## Verificări

- Compilare Python și 25 de teste automate prin `python -m unittest discover -s tests` cu QT_QPA_PLATFORM=offscreen.
- Pornire și închidere cu profil temporar, navigare între taburi, Info, Statistici și schimbări rapide la scalare de 150%. Integrarea cu sistemul de operare a fost simulată. Pentru paginile cu efecte de opacitate suprapuse, tranziția folosește temporar un cadru capturat. Astfel se evită conflictele dintre operațiile de desenare Qt. Animațiile interne pot rămâne vizual fixe pe durata scurtă a estompării.
- Scanare asincronă a 10 fișiere WAV temporare, generare waveform și rescanare după eliminarea unei piese. Au rămas nouă înregistrări și nouă waveform-uri.
- Redare WAV silențioasă cu BASS, EQ, reverb, limiter și Wider VST, inclusiv reîncărcare și comutare DSP.
- Discord și rețea verificate cu servicii simulate. Testele nu acoperă ascultarea pe echipamente reale, comparația vizuală manuală, instalatoarele sau celelalte sisteme de operare.
