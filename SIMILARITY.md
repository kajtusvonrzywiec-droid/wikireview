# WikiReview PL 0.3.12 — podobieństwo do wycofanych zmian

## Zakres

Analiza porównuje zmiany netto między oczekującą a przejrzaną wersją z odwrotnością maksymalnie czterech wcześniejszych **oznaczonych** operacji wycofania w tym samym artykule. Wykorzystuje istniejący 90-dniowy odczyt historii (limit 1500 wersji, lista do 12 operacji); wybiera najnowsze przed rozpoczęciem oczekiwania aktualnego zakresu. Wycofanie z tagiem może zawierać dodatkowe zmiany, więc dopasowanie nie dowodzi, że akurat ten fragment był powodem wycofania. Pomija wycofania w bieżącym zakresie, niezidentyfikowane operacje, niedostępne wersje i niemożliwe do odczytania pary. Nie wykrywa zmian od razu przywróconych w ramach oczekującej sekwencji (analiza netto). Nie jest to analiza semantyczna, klasyfikator wandalizmu ani ocena jakości źródeł.

Porównanie liniowe, następnie tokenowe wydziela dodane/usunięte ciągi. Porównujemy dodanie z wcześniejszym dodaniem, a usunięcie z wcześniejszym usunięciem (odwracając operację wycofania). Pomijamy bardzo krótkie, typowe fragmenty (minimum 4 tokeny zawierające znak słowa albo link). Identyczność oznacza równość ciągów tokenów z pominięciem odstępów, nie całych edycji. Dla pozostałych przypadków wskaźnik Dice'a na zbiorach trójek sąsiednich tokenów (bez rozróżniania wielkości liter); próg sygnału 55%, dużego podobieństwa 75%. Wartości są początkowymi nastawami heurystycznymi; nie są prawdopodobieństwem błędu ani zweryfikowanymi progami trafności. Wyświetlamy najsilniejsze dopasowanie, do 500 znaków na fragment (tokenizowany, nie wierny cytat). Porównania historyczne otwierają operację wycofania i jej rodzica, niekoniecznie jedną pierwotną edycję.

## Zasoby i bezpieczeństwo

- Tylko otwarty artykuł, po zakończeniu bieżącego pobierania porównania w tej karcie. Opcjonalny przełącznik automatyki, ręczny przycisk. Zamknięcie karty przed rozpoczęciem zapytania odwołuje jego zaplanowanie, rozpoczęta operacja może się zakończyć dla wspólnego cache.
- Ponowne użycie istniejącego cache historii i pełnego wikikodu z porównania, jeśli dostępny. Brak wcześniejszych wycofań = brak pobierania tekstów do analizy. Na pierwszą analizę maks. 3 strony historii + 1 zbiorcze pobranie bieżących wersji + do 2 zbiorczych pobrań historycznych par, bez ponowień błędów. W przypadku ponownego użycia kodu zapytanie o widoczność zastępuje pobranie bieżącego tekstu. Cache hit z użytymi tekstami: jedno zbiorcze zapytanie o widoczność (nie ponowna analiza). Aktualne ograniczenia API i mechanizmy retry pozostają.
- Limity ochronne pilotażu: 250 000 znaków na wersję przy obliczaniu, budżet iloczynu długości sekwencji 2 mln na parę, 12 tys. tokenów zmienionych bloków, 100 fragmentów, 2500 par fragmentów na kierunek; większe lub niepełne przypadki oznaczane jako niepełne. Zawartość jest pobierana przed kontrolą długości, więc limity CPU nie są limitami rozmiaru odpowiedzi API. Te ograniczenia służą ostrożnemu testowaniu, wymagają pomiarów na prawdziwych danych.
- Wspólny cache procesu: maks. 256 wyników, 10 minut (tak samo jak historia); klucz strona + obie wersje + wersja algorytmu. Teksty, fragmenty i wyniki nie trafiają do SQLite ani MariaDB. Wyniki z użytymi fragmentami przed ponownym podaniem mają sprawdzane publiczne SHA1 i dostępność wersji; brak dostępu lub awaria weryfikacji usuwa wynik. Wygasłe dane są usuwane przy operacjach cache; synchronizacja unieważnia zmienione/oznaczone wrażliwe strony. Nie ma gwarancji natychmiastowego wykrycia ukrycia wersji lub cofnięcia tagu bez zdarzenia; nie można też wycofać tekstu już otrzymanego przez przeglądarkę.
- Deduplikacja w obrębie procesu; jeden aktywny przebieg dla różnych kluczy, bez kolejki analiz w tle. Przy zajętym module klient może ponowić próbę. Globalna blokada API z 0.3.11 pozostaje; dodatkowe zapytania mogą konkurować z innymi użytkownikami w pilotażu. Na potrzeby wielu procesów konieczne będą osobne rozwiązania.
- Filtr odczytuje migawkę cache bez zapytań do Wikipedii; brak analizy jest odrębny od wyniku negatywnego, częściowe wyniki oznaczane oddzielnie. Filtr nie uruchamia analiz; wynik może zniknąć po upływie TTL, restarcie lub zmianie wersji. Odczyt szczegółów po otwarciu artykułu ponownie weryfikuje dostępność. Nie wprowadzamy masowego sprawdzania kolejki ani rankingu autorów.

## Pomiary syntetyczne

W `tools/benchmark_similarity.py` porównujemy parę wersji z dopisanym pojedynczym zdaniem i wcześniejszą podobną zmianą. Na lokalnym środowisku testowym (mediana 10 powtórzeń, bez sieci, bez renderowania, bez pobierania historii):

| Niezmienione linie | Znaki tekstu bazowego | Mediana | Szczyt alokacji Python (tracemalloc) |
|---:|---:|---:|---:|
| 100 | 6089 | 0,135 ms | 46,5 KiB |
| 500 | 30889 | 0,595 ms | 244,3 KiB |
| 1000 | 61889 | 1,188 ms | 498,4 KiB |

Syntetyczny przypadek zwrócił 78% podobieństwa. Nie są to pomiary czasu odpowiedzi API, kosztu pełnej analizy czterech historii, trudnych diffów lub wydajności produkcyjnej. Nie ustalono trafności heurystyki na reprezentatywnej próbie plwiki; progi i limity wymagają kalibracji przed wdrożeniem produkcyjnym. Metryki procesu `similarity_hit`, `similarity_miss`, `similarity_ms` (łączny czas przebiegów) dostępne z dotychczasowymi lokalnymi metrykami.

## Weryfikacja wydania

128 testów automatycznych (112 wcześniejszych + 16 nowych), kontrola składni JS i test HTTP lokalnego serwera demo: strona startowa, wynik analizy, filtr dokładny i brak analizy. Chromium zablokował nawigację do localhost (`ERR_BLOCKED_BY_ADMINISTRATOR`), więc nie potwierdzono renderowania i obsługi interfejsu w przeglądarce. Nie wykonywano rzeczywistych testów API plwiki, OAuth, ToolsDB ani zmian Wikipedii. W demo otwórz „Tramwaje w Katowicach” (identyczny fragment) i „Powstania śląskie” (podobny fragment). Wyłącz przełącznik automatyki i sprawdź ręczne uruchomienie. Po zastosowaniu filtra wyniki pochodzą tylko z aktualnego cache. Zachowaj bazy SQLite podczas aktualizacji.
