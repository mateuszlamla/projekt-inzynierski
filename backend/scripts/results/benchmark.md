# Benchmark: Polars (silnik aplikacji) i pandas

Środowisko: Linux x86_64, 12 wątków, RAM 16 GB; Python 3.11.18, polars 2.2.0, pandas 3.1.2, pyarrow 27.0.0.

Czas to mediana z 3 powtórzeń, pamięć to najwyższy szczyt całego procesu (razem z interpreterem i bibliotekami). Każdy pomiar w osobnym procesie.
Polars działa przez funkcje aplikacji (import obejmuje wykrywanie kodowania, separatora i ostrzeżenia), pandas z domyślnymi ustawieniami.

## 100 000 wierszy

| Operacja | Polars [s] | pandas [s] | Polars [MB] | pandas [MB] |
|---|---:|---:|---:|---:|
| Import CSV do Parquet | 0,036 | 0,050 | 130 | 158 |
| Filtr a > 500 z zapisem | 0,010 | 0,048 | 109 | 219 |
| Uzupełnienie braków średnią | 0,016 | 0,054 | 116 | 220 |
| Usunięcie duplikatów | 0,015 | 0,043 | 105 | 210 |
| Złączenie ze słownikiem | 0,016 | 0,067 | 130 | 220 |
| Grupowanie: suma i średnia | 0,009 | 0,040 | 100 | 177 |
| Podgląd 200 wierszy ze środka | 0,009 | 0,032 | 95 | 195 |

## 1 000 000 wierszy

| Operacja | Polars [s] | pandas [s] | Polars [MB] | pandas [MB] |
|---|---:|---:|---:|---:|
| Import CSV do Parquet | 0,090 | 0,156 | 252 | 260 |
| Filtr a > 500 z zapisem | 0,029 | 0,141 | 160 | 421 |
| Uzupełnienie braków średnią | 0,030 | 0,152 | 175 | 394 |
| Usunięcie duplikatów | 0,034 | 0,100 | 161 | 412 |
| Złączenie ze słownikiem | 0,047 | 0,227 | 262 | 482 |
| Grupowanie: suma i średnia | 0,014 | 0,080 | 129 | 321 |
| Podgląd 200 wierszy ze środka | 0,008 | 0,051 | 95 | 356 |

## 10 000 000 wierszy

| Operacja | Polars [s] | pandas [s] | Polars [MB] | pandas [MB] |
|---|---:|---:|---:|---:|
| Import CSV do Parquet | 0,530 | 1,157 | 778 | 1319 |
| Filtr a > 500 z zapisem | 0,126 | 1,348 | 259 | 1872 |
| Uzupełnienie braków średnią | 0,202 | 1,103 | 528 | 1431 |
| Usunięcie duplikatów | 0,185 | 0,583 | 293 | 1680 |
| Złączenie ze słownikiem | 0,282 | 2,545 | 572 | 2588 |
| Grupowanie: suma i średnia | 0,057 | 0,376 | 220 | 1077 |
| Podgląd 200 wierszy ze środka | 0,009 | 0,228 | 95 | 1312 |
