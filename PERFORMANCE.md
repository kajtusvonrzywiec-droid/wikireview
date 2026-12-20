# WikiReview PL 0.3.11 — optymalizacja i walidacja

## Aktualizacja
1. Zatrzymaj poprzednią aplikację (Ctrl+C). Zrób kopię katalogu wraz z bazami `demo.sqlite3` i `wikireview.sqlite3`.
2. Rozpakuj ZIP. Zastąp pliki programu, zachowując istniejące bazy. Nie zastępuj ich pustymi bazami i nie usuwaj danych przeglądarki. Nowe tabele i indeksy powstaną automatycznie. Archiwum nie zawiera bazy użytkownika.
3. Uruchom `py app.py --demo`. Adres http://127.0.0.1:8000. W CMD można też wykonać `py -m unittest discover -s tests -q`.

## Zakres zmian
- 0.3.11–0.3.13 w jednym pakiecie: grupowanie SQL, indeksy, lekka migawka, wersjonowana pamięć podręczna bez tekstów na dysku, współdzielona historia, paginacja, leniwe ładowanie historii zgłoszeń i formatu porównania, przyrostowa synchronizacja (opcja pilotażowa), przyrostowe dzienne statystyki.
- Równoczesne odczyty tej samej historii i porównania są koordynowane w jednym procesie; trwałe dane znaczników i rozmiarów są dostępne w obu adapterach DB. Nie ma jeszcze rozproszonego mechanizmu single-flight między procesami, centralnej kolejki zadań analitycznych ani panelu administratora.
- Klucze cache porównania zawierają pageid/rev/stable/format/wersję algorytmu; cache znaczników również ma identyfikatory obu wersji i wersję algorytmu. Rozmiary wersji to oddzielne metadane. Dane z pamięci trwałej mają czas ważności i są usuwane podczas synchronizacji/odczytu rozmiarów lub zapisu cache. W trybie przyrostowym zdarzenia wrażliwe unieważniają cache; w razie problemu pełny skan. Treści porównań nie są przechowywane na dysku; przed wydaniem istniejącego wyniku z RAM ponownie sprawdzamy publiczną dostępność wersji przez SHA1. Renderowany tekst i metadane mogą zmieniać się mimo stałego ID: obowiązuje ograniczona ważność cache, a nie bezterminowa aktualność.
- Pełna synchronizacja domyślna. Przyrost jest eksperymentalny: recentchanges i publiczne rejestry (review/delete/move/merge), odpytywanie aktualnego stanu strony, nie wnioskowanie o przejrzeniu tylko z samego zdarzenia. Kursor i migawka publikowane razem. Okno nakłada się, pełna kontrola okresowa pozostaje. Ukryte zdarzenia, zdarzenia niewidoczne dla API i przeliczenia kategorii przez szablony mogą wymagać pełnego uzgodnienia. Nie używać jako jedynego źródła bezpieczeństwa rzeczywistych operacji. Nie testowano z API plwiki na żywo. Lokalny tryb `app.py` nie używa nowego przyrostu; można go testować na centralnej SQLite.
- Statystyki: identyfikatory logid i kursor dzisiejszego dnia zapisywane razem, ponowienia nie dublują liczników. Ostateczne liczenie dnia z pełnego rejestru; bieżący licznik prowizoryczny. Dawne zgłoszenia nie są usuwane. Agregacja w SQL ogranicza transfer, ale nie jest trwałym licznikiem zdarzeń wszystkich operacji.
- Wciąż obowiązują: ręczne przejrzenia/wycofania w demo, żadnej edycji rzeczywistej; brak automatycznych ocen autorów; niezależne zgłoszenia. Nie dodano nowych funkcji analitycznych ani osobnego panelu nowych artykułów.

## Pomiary syntetyczne (SQLite, Python, offline)
Powtarzalny skrypt: `python tools/benchmark.py`. Mediana trzech prób przygotowania i serializacji JSON, bez sieci, renderowania i równoczesnego ruchu. Baseline 0.3.10 z tym samym skryptem i `--legacy`; wersja 0.3.11 w trybie strony 1.

| Kolejka | 0.3.10 JSON (B) | 0.3.11 JSON (B) | 0.3.10 ms | 0.3.11 ms |
|---:|---:|---:|---:|---:|
| 1000 | 310795 | 13299 | 16,34 | 11,91 |
| 10000 | 3109800 | 13303 | 92,26 | 83,91 |
| 30000 | 9349799 | 13303 | 369,59 | 225,40 |

Odczyt 3000 zgłoszeń z historią: 281,01 ms → 20,99 ms. Wartości orientacyjne, nie gwarantują czasu produkcyjnego. Paginacja ogranicza głównie transfer i obciążenie klienta; filtr nadal przechodzi przez pełną kolejkę po stronie serwera. Nie mierzono produkcyjnego CPU/RAM ani przepustowości. Żadne nowe limity produkcyjne nie zostały dobrane na podstawie tych danych; czasy ważności/rozmiary cache i okna synchronizacji są technicznymi parametrami pilotażowymi.

## Walidacja i ograniczenia
112 testów automatycznych (98 dotychczasowych + 14 nowych); trzy dotychczasowe fixture/asercje dostosowane do sprawdzania identyfikatora strony i dodatkowej weryfikacji dostępności wersji. Nowe testy: paginacja i globalny porządek, losowość, cache trwały i wygasanie, współbieżność, ochrona ukrytych wersji, leniwe ładowanie, migawka, przyrost oraz deduplikacja rejestru. Składnia JS sprawdzona. Test Chromium przez localhost i przechwytywaną domenę zablokowany przez politykę środowiska; nie oznacza potwierdzenia działania UI. Nie wykonano testów na żywo OAuth, MariaDB i API. Wymagane przed pilotażem.
