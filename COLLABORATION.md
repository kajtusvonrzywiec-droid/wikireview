# WikiReview PL 0.3.18 — współpraca, osobista kolejka, analiza charakteru zmian

## Uruchomienie lokalne

Zatrzymaj poprzednią wersję (Ctrl+C). Zrób kopię katalogu razem z demo.sqlite3 i wikireview.sqlite3. Rozpakuj komplet plików 0.3.18 i zachowaj dotychczasowe bazy: skopiuj pliki baz do nowego katalogu albo zastąp pliki programu, nie dotykając baz. Archiwum nie zawiera bazy użytkownika. Następnie w CMD:

    py app.py --demo

Otwórz http://127.0.0.1:8000. Lokalne zapisane filtry zachowują się przy używaniu tego samego adresu i portu. Wydanie nie włącza żadnego zapisu na Wikipedii.

## 1. Równoczesne przeglądanie

- Zaznacz **Pokaż, że sprawdzam** w ustawieniach kolejki (dobrowolne, domyślnie wyłączone dla każdego profilu). Otwórz artykuł. W drugiej karcie/przeglądarce otwórz tę samą kolejkę jako inny profil demo (np. Redaktor B). W wierszu artykułu pojawi się „Sprawdza: Redaktor A”. Dodatkowe osoby są w podpowiedzi po najechaniu.
- To nie rezerwacja, blokada, przydział ani potwierdzenie przejrzenia. Każdy nadal może otworzyć artykuł. Przy różnych wersjach pojawia się oznaczenie innej wersji.
- Sygnał w pamięci jednego procesu, jeden nadawany zakres na konto; ostatnia aktywnie odświeżana karta może przejąć sygnał. Zwinięcie artykułu, zmiana profilu, ukrycie karty lub wyłączenie ustawienia próbuje go zwolnić. Zniknięcie po awarii/utracie połączenia: 90 s od ostatniego odnowienia. Odpytywanie w widocznej karcie co 30 s, zatrzymywane po 3 min bezczynności; przy bezczynności próbujemy zwolnić sygnał. Zmiany mogą stać się widoczne u innego użytkownika dopiero przy następnym odpytywaniu.
- POST /api/collaboration, operacja presence, bez zapisywania do bazy i pobierania danych artykułów z API; nie wyłącza istniejącej okresowej kontroli praw zalogowanego redaktora. Wstępny bezpiecznik pilotażu: do 40 widocznych identyfikatorów w żądaniu i do 2000 aktywnych sygnałów. Nie są to limity docelowe ustalane przez testy produkcyjne. Przy wielu replikach potrzebna będzie wspólna koordynacja, tak jak przy sesjach.
- Nie rejestrujemy historii biernego przeglądania. Poprzednio odrzucony mechanizm wyłącznej rezerwacji pozostaje nieobecny.

## 2. Na później

Przycisk **Na później** przy artykule przełącza prywatną zakładkę, bez naliczania pominięć, zgłaszania problemu i zatwierdzania. Zakładka w górnym menu pokazuje wszystkie zapisane strony obecne w dostępnej kolejce, w tym nowe artykuły i przekierowania. Zmiana wersji od czasu odłożenia jest zaznaczona; nie otwieramy starej treści zamiast nowej. Po przejrzeniu lub zniknięciu z próbki wpis pozostaje na liście pomocniczej aż do ręcznego usunięcia. Brak w migawce nie dowodzi usunięcia strony z Wikipedii. Poza dostępną migawką identyfikatorem jest numer strony, nie utrwalony potencjalnie nieaktualny tytuł. Osobisty limit pilotażu: 500 zapisanych stron; wpisy nie mają automatycznego terminu wygaśnięcia.

## 3. Moje zgłoszenia

- Problemy: aktywne, rozwiązane/zamknięte, wycofane i nieaktualne; liczby potwierdzeń i komentarzy, ostatnie zdarzenie/autor, rozwijana historia (jak w poprzednim widoku). Zamknięcie po przejrzeniu nie dowodzi naprawienia wszystkich problemów. Własny panel zawiera także zgłoszenia, których nie ma już w kolejce.
- Wysłane prośby: nadal aktywne prośby skierowane przez Ciebie do innych osób. Można je cofnąć. Nie tworzymy historii odmów ani treści zakończonych próśb.
- EK/DNU: stan zgłoszeń przypisanych do konta po wprowadzeniu rejestru autorstwa w 0.3.18. Zachowujemy wynik z rejestru już istniejącego w 0.3.17. Starsze operacje bez przypisania autora nie są dopasowywane przez zgadywanie. Reset decyzji demo usuwa również przypisania tych decyzji.
- Nowe zgłoszenia problemów przypisane do stabilnego identyfikatora OAuth (lokalnie do symulowanego profilu); wcześniejsze zgłoszenia mają tylko historyczną nazwę autora. Dla wcześniejszych wpisów używamy dokładnej nazwy konta, bez odtwarzania powiązań przy zmianach nazw. Ponowne otwarcie istniejącego zgłoszenia zachowuje jego pierwotnego autora.
- 40 pozycji na stronę. Tytuły pochodzą z dostępnej migawki, a jeśli jej brak — pokazujemy numer strony. Kliknięcie tytułu otwiera aktualną kolejkę zawężoną do identyfikatora strony (nie reaktywuje starych decyzji). W realnym trybie dostępny również odnośnik do Wikipedii. Panel czyta bazę, nie pobiera historii całej Wikipedii.

## 4. Charakter zmian

Domyślnie analizowany **wyłącznie otwarty zakres zmian**, już po podstawowym porównaniu. Można wyłączyć automatyczne uruchamianie (ustawienie „Analiza zmian”) i uruchomić ręcznie. Bez SI, bez zewnętrznych usług, bez automatycznych zgłoszeń i wycofań. W bocznej kolumnie do dwóch najważniejszych sygnałów oraz przycisk szczegółów. Obliczamy wielozbiory wywołań przypisów, linków, kategorii, URL-i, szablonów, jawnie nazwanych infoboksów, nagłówków i liczb; usunięcia wybranych szablonów problemów i zmiany wierszy podobnych do akapitów. Modyfikacja elementu może pojawić się jako jedno dodanie i jedno usunięcie. Analiza wierszy bez znacznika ref w danym wierszu nie sprawdza poprawności ani kompletności uźródłowienia. Pomiary dotyczą wikikodu, nie renderowanej i rozwiniętej treści, nie wykrywają wszystkich zmian ani martwych linków.

Dane liczbowe bez treści z algorytmu 1 są buforowane w RAM według pageid, rev, stable i wersji algorytmu (maks. 256, 10 minut). Bieżące pary publicznego wikikodu współdzielą bufor z dotychczasowym porównaniem wikikodu i podobieństwem (maks. 8 par o łącznym rozmiarze do 240 tys. znaków na parę, 10 minut). Blokady per para deduplikują pobranie (przy ponownym wykorzystaniu sprawdzamy publiczną dostępność wersji) lub powtórzenie analizy. Sama analiza ma jeden slot, przy zajęciu zwraca „Analiza zajęta” bez kolejki prac. Wygaszenie/usunięcie przy kolejnych operacjach lub synchronizacji; ukrycie wersji przy ponownym odczycie powoduje odrzucenie cache. Nie przechowujemy tekstów na dysku. Zakres większy niż limit albo wadliwy wikikod może dać stan niepełny, a błąd API – niedostępny. Brak analizy nie jest wynikiem negatywnym. Nie analizujemy całej kolejki ani nowych stron bez pary wersji.

Syntetyczny pomiar mediany siedmiu prób, Python lokalnie offline: python tools/benchmark_structure.py. W tym przebiegu: 15 417 znaków ok. 1,5 ms; 77 017 znaków ok. 7,3 ms; 200 217 znaków ok. 21,5 ms. 200 tys. znaków niezamkniętych przypisów: ok. 14,5 ms, wynik niepełny. Ograniczenia rozmiaru są wstępnymi zabezpieczeniami opartymi na tym sprawdzeniu, bez gwarancji czasu produkcyjnego; potrzebne pomiary API, wieloużytkownikowe i Toolforge.

## 5. Specjalizacje

Przycisk **Moje specjalizacje**: wybór maksymalnie 8 z 18 obszarów (np. historia, transport, energetyka). Jest to samodzielna deklaracja zainteresowań, nie weryfikacja kompetencji. Wyczyszczenie listy usuwa deklarację. W oknie „Poproś o pomoc” redaktorzy przyjmujący prośby i mający zadeklarowaną specjalizację podobną do słów w już pobranych kategoriach artykułu są umieszczeni na początku listy i oznaczeni ★. Pozostali są dostępni jak wcześniej. Wynik może być nietrafny i nie obejmuje drzewa kategorii; nie uruchamiamy dodatkowych zapytań API. Nie tworzymy odrębnych uprawnień, rankingów ani wysyłania próśb bez decyzji nadawcy.

## Migracje, walidacja i ograniczenia

Dodatkowe tabele: wr_later, wr_expertise, wr_report_owner, wr_triage_owner i indeksy. Migracje addytywne w SQLite i ścieżka MariaDB; nie usuwają wcześniejszych danych. Tożsamość w pilotażu jest z sesji, operacje POST wymagają dotychczasowego CSRF/Origin. Lokalne profile nadal są symulacją, nie uwierzytelnieniem. Specjalizacje są edytowalne tylko przez redaktorów; zakładki na później również w trybie odczytu. Warto ustalić docelową retencję prywatnych kolejek i specjalizacji.

- py -m unittest discover -s tests -q: 207/207 (179 dotychczasowych + 28 nowych).
- Próbna migracja bazy utworzonej przez oryginalną wersję 0.3.17: zachowano zgłoszenie problemu, pominięcie i wpis DNU; dawne DNU bez autora nie zostało błędnie przypisane.
- py tools/test_http_0318.py: lokalny test rzeczywistego HTTP, dwie symulowane tożsamości, pięć nowych funkcji i podstawowe trasy.
- Składnia wszystkich plików JavaScript sprawdzona przez Node; zgodność identyfikatorów HTML z odwołaniami w JS i kolejność skryptów sprawdzone statycznie. Próba uruchomienia Chromium nieudana z powodu brakującego pliku wykonywalnego przeglądarki w środowisku testowym. Dlatego nie potwierdzono renderowania ani obsługi interfejsu w rzeczywistej przeglądarce; przetestuj wizualnie w swoim lokalnym demo (zwłaszcza układ na szerokim i wąskim ekranie).
- Nie testowano realnego OAuth/MariaDB/API plwiki ani współdzielenia między wieloma procesami Toolforge. Rzeczywiste edycje Wikipedii pozostają wyłączone. Przed pilotażem przetestować uprawnienia, retencję i obciążenie w warunkach docelowych.
