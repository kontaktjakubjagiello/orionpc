# Sprzęt referencyjny i użycie zasobów (2026-11-26)

Maszyna pomiarowa, na której powstały `docs/PERFORMANCE.md`:

| Element | Wartość | Uwaga |
|---|---|---|
| CPU | Intel Core Ultra 9 275HX, 24 rdzenie / 24 wątki, 2,7 GHz bazowo | hybrydowy (P+E) |
| RAM | 32 GB, 2 × 16 GB, **5600 MT/s ustawione = 5600 katalogowo** | XMP/EXPO aktywne, dual channel |
| GPU | RTX 5080 Laptop, 16 GB | Vulkan |
| System | Windows 11 | `TdrDelay=20` |

## Użycie w trakcie gry (średnia z 6 s, scena świata)

- wątki zajęte powyżej 20%: **6 z 138**,
- suma CPU: **408% z 2400%** (~17%),
- GPU: 10,5 ms na klatkę (karta ma zapas),
- RAM: pełna prędkość, brak wąskiego gardła po stronie pamięci.

**Wniosek:** wąskim gardłem nie jest ani taktowanie RAM, ani liczba rdzeni — proces nie ma czego na nie
rozdzielić. Praca siedzi w kilku etapach: nagrywanie list przez tytuł, jeden wątek submitujący i zależne
przygotowanie. Cała dalsza optymalizacja musi więc **poszerzać te etapy**, a nie dokładać wątków.

Dlatego odrzucone zostały próby samego dokładania równoległości (`RELAY=8`, `MAP_THREADS=2`, `LAND_THREADS=16`,
`THIN_THREADS=24`) — dawały szum, a nie zysk.
