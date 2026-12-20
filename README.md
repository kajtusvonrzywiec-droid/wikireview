# WikiReview PL 0.3.21 — kandydat do pilotażu Toolforge

## Zmiany w 0.3.21 — licencje i autorstwo
- Jednoznaczne oznaczenie własnego kodu jako AGPL-3.0-or-later; plik LICENSE zachowuje pełny tekst licencji.
- Dane przejęte z gadżetów (10 etykiet przenoszenia do brudnopisu i 20 powodów EK) wydzielono do plików JSON w `third_party/` na CC-BY-SA-4.0.
- Dodano [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) z pochodzeniem, uznaniem autorstwa, licencjami zależności i zakresem weryfikacji.
- Zachowano wszystkie etykiety, identyfikatory, kolejność, skróty, teksty zaleceń i działanie formularzy. Bez migracji bazy danych, zmian uprawnień, zasad prywatności ani rzeczywistych operacji edycyjnych.

## Licencja
Własny kod źródłowy WikiReview, wraz z testami i dokumentacją projektu, jest udostępniany na warunkach GNU Affero General Public License, wersja 3 lub (według wyboru odbiorcy) dowolna późniejsza wersja opublikowana przez Free Software Foundation (**AGPL-3.0-or-later**). Pełny tekst: [LICENSE](LICENSE). Wyjątki: dane pochodzące z gadżetów w `third_party/*.json` są na CC-BY-SA-4.0; zależności i treści Wikipedii zachowują własne licencje. Szczegóły: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
  
## Zmiany w 0.3.20 — Od autora
- W zakładce O WikiReview dodano zaakceptowany tekst o przyczynach zaległości, celach projektu, statystykach i współpracy redaktorów, podpisany pseudonimem Kajtus von Rzywiec.
- Bez zmian w funkcjonalności, bazie danych, zasadach prywatności i uprawnieniach.

## Zmiany w 0.3.19 — prywatność, kopie i użyteczność
- E — Na później (dodanie/usunięcie), legenda skrótów zaktualizowana.
- Wykres dzienny: skumulowane słupki, suma i udział WikiReview, gęstsze daty, brak danych nie jest zerem.
- Uzupełnione O WikiReview, prywatność i kontakt. AGPL-3.0 (LICENSE).
- Nowe wiadomości próśb o pomoc są wspólne w demo; na serwerze domyślnie prywatne do potwierdzenia zasad WMCS i ustawienia WR_PUBLIC_HELP_NOTES=1. Dawne wiadomości pozostają prywatne.
- Metadane historii (autor, komentarz): ponowna zbiorcza kontrola publicznej widoczności przed wydaniem cache; współbieżne żądania współdzielą weryfikację. Nie pobieramy ponownie treści artykułów tylko w tym celu.
- Eksport danych własnego konta (serwer) i narzędzia opiekuna do zweryfikowanych wniosków, redakcji komentarzy oraz retencji. Retencja domyślnie tylko raport liczebności, nie usuwa automatycznie danych przed konfiguracją.
- Szyfrowane kopie wybranych tabel, rotacja 30 dni, test odtworzenia do nowej lokalnej bazy i odczyt stanu plików w panelu technicznym. Kopie nie są uruchamiane ani przesyłane do zewnętrznego magazynu bez konfiguracji. Zob. BACKUP.md i PRIVACY_OPERATIONS.md.
- Kod nadal nie edytuje Wikipedii. Nie wdrażano ani nie testowano z rzeczywistym OAuth, MariaDB lub Toolforge.

**Aktualizacja lokalna:** zatrzymaj poprzednią aplikację. Rozpakuj nowy ZIP do nowego folderu; zachowaj kopię swoich plików `demo.sqlite3` / `wikireview.sqlite3` i skopiuj odpowiednią zamkniętą bazę do nowego folderu, jeśli chcesz zachować dane. Migracje są addytywne. Nie importuj demo do produkcji.


## Zmiany w 0.3.18 — współpraca i charakter zmian

- Dobrowolny, niewyłączny sygnał „Pokaż, że sprawdzam” wyświetlany w wierszach innych użytkowników. Wygasa automatycznie, nie tworzy historii ani rezerwacji.
- Prywatna kolejka „Na później” (także nowe strony i przekierowania), informacja o nowej wersji, możliwość usunięcia zapisu także poza aktualną migawką.
- „Moje zgłoszenia”: wszystkie stany własnych problemów, reakcje, aktywne wysłane prośby o pomoc oraz wyniki nowych zgłoszeń EK/DNU przypisanych do konta. Nie przypisujemy wstecz nieznanych autorów.
- Lekka, opcjonalna automatyczna analiza struktury dokładnych wersji, bez SI; wyniki i bieżący wikikod we wspólnym ograniczonym cache RAM. Wersje ukryte nie mogą być ponownie podawane z cache. Analiza nie oznacza oceny poprawności ani automatycznego działania.
- Dobrowolne specjalizacje redaktorów i podpowiedzi odbiorców próśb według już pobranych kategorii. Zachowanie dotychczasowych zasad pomocy i uprawnień.
- Szczegółowe testy, pomiary, migracja i ograniczenia: [COLLABORATION.md](COLLABORATION.md). Nadal bez rzeczywistych operacji edycyjnych na Wikipedii.

## Zmiany w 0.3.17 — EK, DNU i statystyki działań

- Formularze wzorowane na AjaxQuickDelete: komplet 20 szybkich powodów EK, własne uzasadnienie, adres źródła NPA, typ zgłoszenia DNU, sugestia biografii na podstawie kategorii, szablon Sprawdź w źródłach, wybór wikiprojektów (demo), poprzednie dyskusje i podgląd planu operacji. Autorstwo w O WikiReview. Brak zapisu na Wikipedii.
- Osobny trwały rejestr działań, niezależny od aktualnego stanu kolejki; zachowuje zgłoszenia EK i DNU po późniejszych decyzjach. Zapis wszystkich wybranych powodów przeniesienia do brudnopisu. Migracja jedynie zachowanych starych decyzji; nie odtwarza utraconych danych.
- Statystyki działań, powodów przenosin i EK oraz rozstrzygnięć zgłoszeń (od początku / 30 dni / 7 dni / dzisiaj). Rozstrzygnięcia demo można symulować jako Administrator demo w kolejce lub w statystykach. Demo i dane realne są rozdzielone.
- Eksperymentalna synchronizacja wyników realnych zgłoszeń (tylko odczyt, obecnie brak takich zgłoszeń). `archive_stats.py` uwzględnia statystyki dzienne; nie skanuje całej Poczekalni. Niejednoznaczne wyniki pozostają nieustalone. Szczegóły: `DELETION.md`.

## Zmiany w 0.3.16 — przenoszenie do brudnopisu

- Formularz wzorowany na gadżecie move-to-sandbox 9.1: domyślna podstrona autora, opis przenosin, dziesięć zaleceń, edytowalna wiadomość, kontrola kolizji z innymi symulacjami, blokada DNU. Bez zapisu na Wikipedii. Zob. `DRAFT_MOVE.md`.

## Zmiany w 0.3.15 — pierwsze przejrzenie i przekierowania

- Zakładka Nowe artykuły, osobne listy Artykuły / Przekierowania bez wersji przejrzanej (stable=0 jako wewnętrzny znacznik, nie identyfikator MediaWiki). Pełny uproszczony podgląd tekstowy lub wikikod na żądanie; przekierowania pokazują cel i stan, bez pobierania treści celu.
- D – Do brudnopisu (artykuły), G – Do usunięcia. Symulacje z obowiązkowym uzasadnieniem; EK/DNU oznaczają stronę, nie usuwają jej z kolejki ani nie zamykają zgłoszeń. Usuń dostępne dla profilu Administrator demo. Brak rzeczywistych operacji edycyjnych, powiadomień i oznaczania EK/DNU w Wikipedii.
- Historia publicznych usunięć i przenosin pod sprawdzanym tytułem, z ograniczonym śledzeniem znanych brudnopisów, szczegółami na żądanie i filtrem zapisanych wyników. Brak dopasowania nie oznacza braku zdarzeń ani identyczności treści. Nie odtwarzamy ukrytych wersji.
- Wspólne zgłoszenia, pomoc, filtry, pominięcia i statystyki. Liczniki według rodzaju kolejki; symulacje nie są liczone jako przejrzenia.
- Wiek w rzeczywistych danych to minimum od ostatniej edycji (API nie podaje daty utworzenia zbiorczo). Pierwsza dostępna edycja może być odczytana w szczegółach przy krótkiej historii. Zmiany względem braku wersji nie są zwykłym diffem; nie udostępniamy częściowego przejrzenia i analizy podobieństwa w tej kolejce.
- Serwer: opcjonalny parametr `python sync_queue.py --include-new` pobiera pełną migawkę nowych stron. Nie uruchamia się automatycznie w istniejących wdrożeniach. Szczegóły i ograniczenia: NEW_PAGES.md.

## Zmiany w 0.3.14 — skróty, kategorie i strona projektu

- Nowe skróty główne A/S/D/F/Spacja, kontekstowe skróty A/S/D/F/G/Z/X/C/V/B, etykiety w nawiasach. Włączane dotychczasowym ustawieniem; wybór powodu nie zatwierdza operacji.
- Dodano Gen SI i Niekonsekwencja jako odrębne kategorie zgłoszeń i powodów wycofania, bez zmiany identyfikatorów wcześniejszych kategorii. Zgłoszenie jest decyzją redaktora, nie automatycznym wykryciem SI.
- Kompaktowe przyciski o szerokości dopasowanej do tekstu, zawijane przy braku miejsca. Na szerokim ekranie kolejka wykorzystuje do 1500 px szerokości; strona informacyjna pozostaje węższa.
- Naprawiono pomijanie kryterium podobieństwa w eksporcie WR1 (odczyt wcześniejszych kodów bez zmian).
- Zakładka O WikiReview (templates/about.html), statyczna strona z krótkim opisem i instrukcją skrótów. Bez dodatkowych zapytań API. Docelowy opis, licencja i kontakt do uzupełnienia przez opiekuna projektu.

## Zmiany w 0.3.13 — współpraca i kompaktowy interfejs

- Krótkie ostrzeżenie o podobieństwie w prawej kolumnie, pod jednowierszowym przyciskiem „Pozostałe zmiany tego autora”. Szczegóły i porównanie fragmentów w oknie dialogowym, bez określenia „tokenizacja” w interfejsie. Algorytm bez zmian.
- Przy aktywnym problemie: „@ Poproś o pomoc”, wybór zarejestrowanego redaktora WikiReview, opcjonalna wiadomość, lista aktywnie poproszonych osób. Nie jest to powiadomienie Echo ani wiadomość e-mail.
- Osobna kolejka „Czekające na Twoją pomoc” z liczbą unikalnych artykułów. Wykorzystuje istniejący widok artykułów, nie nadpisuje zapisanych filtrów. Prośby spoza pobranej kolejki są nadal widoczne w uproszczonej liście i można się z nich wykreślić.
- „Wykreśl mnie” w wierszu kolejki usuwa własne prośby przy artykule bez otwierania porównania; przy konkretnym zgłoszeniu usuwa tylko daną własną prośbę (bez naliczenia pominięcia i bez reakcji na problem). Prośby nie znikają po otwarciu, przeczytaniu, potwierdzeniu ani zwykłym pominięciu; kończą się po wycofaniu prośby przez nadawcę lub zamknięciu zgłoszenia.
- Ustawienie przyjmowania próśb, ochrona przed duplikatami i wstępne limity antyspamowe. W demo testuj przez zmianę profilu lokalnego. Na Toolforge odbiorcy są rejestrowani po zalogowaniu OAuth, a tożsamość nadawcy pochodzi z sesji serwera.
- Migracja baz jest addytywna. Nie usuwaj istniejących plików SQLite. Szczegóły w `HELP_REQUESTS.md`.

## Zmiany w 0.3.12 — podobieństwo do wcześniej wycofanych zmian

- Opcjonalna analiza tekstowa w obrębie tego samego artykułu po jego otwarciu, po rozpoczęciu podstawowego porównania. Przełącznik „Sprawdzaj podobieństwo po otwarciu” pozwala wyłączyć automatykę i uruchamiać analizę ręcznie.
- Porównuje kierunkowo wyłącznie zmienione fragmenty wikikodu z odwrotnością wcześniejszych oznaczonych operacji wycofania (rodzic → wycofanie). Nie porównuje całego niezmienionego artykułu ani autorów.
- Wynik informacyjny: identyczny fragment po tokenizacji, podobieństwo trigramów tokenów, data, skrócone fragmenty i odnośniki do obu porównań Wikipedii. Bez automatycznych zgłoszeń, wycofań czy ocen autorów. Demo pokazuje fikcyjne przypadki.
- Filtr wyników z cache: identyczny fragment, duże/dowolne podobieństwo, brak sygnału, brak aktualnej analizy, analiza niepełna. Nie uruchamia masowych analiz; działa także w zapisanych kolejkach i kodach WR1, z zachowaniem odczytu starych kodów.
- Ograniczony cache RAM, współdzielony w procesie, klucz: strona, obie wersje, wersja algorytmu. Ponowny odczyt dopasowania weryfikuje widoczność użytych wersji. Brak trwałego zapisu tekstów, dopasowań czy historii przeglądania. Dane wygasają i są usuwane podczas kolejnych odczytów, zapisu i synchronizacji; po restarcie nie ma wyników. Filtr jest jedynie migawką aktualnego cache, nie weryfikuje każdej wersji przez API.
- Limity pilotażowe, metodologia, pomiary i ograniczenia: [SIMILARITY.md](SIMILARITY.md). Nie zmienia uprawnień, operacji edycyjnych, danych SQLite ani wcześniejszych optymalizacji.

## Zmiany w 0.3.11 — optymalizacja

- Zmieniona etykieta „Przejrzane za pomocą WikiReview”; dane demonstracyjne nadal osobno.
- Rzeczywista paginacja kolejki danych Wikipedii (40 pozycji na odpowiedź), globalne filtry, sortowanie, liczniki, kolejki autora oraz pominięcia. Demo zachowuje dotychczasowe zachowanie. Starszy niepaginowany endpoint pozostaje kompatybilny; statystyki nadal obliczane dla pełnego zakresu.
- Zbiorcze odczyty zgłoszeń i reakcji; historia zgłoszenia dopiero po otwarciu historii w trybie paginowanym. Indeksy dodawane bez usuwania danych.
- Wspólny bufor historii wersji dla szczegółów, porównań edycja po edycji i znaczników. Blokady według klucza (pule blokad), z zachowaniem serializacji komunikacji z API. Porównanie pobiera wybrany format, a przed ponownym podaniem buforowanego tekstu sprawdza widoczność wersji. Wyniki porównań i nazwy autorów/opisy pozostają wyłącznie w RAM.
- Trwały cache rozmiarów oraz ograniczonych, wersjonowanych wyników znaczników w SQLite/ToolsDB; wygasanie i unieważnianie. Nie przechowujemy tekstu artykułów w trwałym cache. Pamięć RAM ma ograniczony rozmiar i czas ważności, nie stanowi gwarancji natychmiastowego wykrycia każdej zmiany widoczności metadanych.
- Wspólna migawka: najpierw sprawdzenie znacznika aktualności; pełny JSON odczytywany dopiero po zmianie. Cache niezmienionych zakresów zachowywany. Dzienny rejestr przejrzeń aktualizowany przyrostowo, z deduplikacją logid i pełnym przeliczeniem zakończonego dnia. Statystyki zgłoszeń grupowane w SQL.
- Eksperymentalna synchronizacja przyrostowa: `python sync_queue.py --sqlite ŚCIEŻKA_DO_BAZY --incremental` (wymaga publicznego `WIKIREVIEW_CONTACT`, korzysta z realnego API). W pilotażu serwerowym `python sync_queue.py --incremental`. Zapis kursora razem z migawką, pełne kontrole okresowe, powrót do pełnego skanu przy błędzie przyrostu. Domyślne `sync` nadal wykonuje pełną synchronizację, dopóki pokrycie zdarzeń plwiki nie zostanie potwierdzone. Lokalny tryb live `app.py` nadal używa dotychczasowego cache kolejki i pełnego pobierania na odświeżenie.
- Lokalne zagregowane metryki procesu: `/api/technical-metrics` (nie endpoint produkcyjny); skrypt `python tools/benchmark.py` mierzy syntetyczne kolejki. Szczegóły, pomiary, ograniczenia i instrukcja aktualizacji: [PERFORMANCE.md](PERFORMANCE.md).
- Bez włączenia rzeczywistych edycji, nowych artykułów, mwedittypes, Lift Wing ani podobieństwa do wycofań.

## Zmiany w 0.3.10

- Import wyłącznie kodem udostępniania; zapisane kolejki i wcześniejsze kody WR1 pozostają zgodne.
- Częściowe przejrzenie w demo: po wybraniu wcześniejszej edycji nowa baza jest zapisywana, późniejsze edycje pozostają w kolejce. Nierozstrzygnięte zgłoszenia nadal są widoczne. Operacje rzeczywiste są wyłączone.
- Znaczniki edycji (OR) z katalogu API oraz filtr wyróżnień DA/AnM i szybkie kolejki pomocy. Wyróżnienia pochodzą z dokładnych nazw kategorii, także ukrytych; po aktualizacji serwera konieczna nowa synchronizacja.
- Historia wycofań do 90 dni, liczby oznaczonych operacji i opisów wskazujących wandalizm; brak automatycznych ocen. Filtry znaczników i historii korzystają z krótkiej pamięci podręcznej, maksymalnie 12 nowych odczytów na żądanie kolejki (historia do 1500 wersji, znaczniki do 5000 wersji). Niepełne wyniki są oznaczone, a nieznane liczniki kolejek jako „–”. Zawęź kryteria lub ponów filtrowanie. Dane demonstracyjne są fikcyjne. Wydajność pełnej kolejki wymaga pilotażu.
- Odłożone: osobny panel nowych artykułów, podobieństwo do wcześniej wycofanych zmian.

## Zmiany w 0.3.9

- Daty w interfejsie: DD-MM i DD-MM-RRRR, godziny historii w strefie Europe/Warsaw. Baza zachowuje daty ISO.
- Wspólny górny pasek: Strona główna, Statystyki, Gdzie potrzebna jest pomoc?
- Eksport zaznaczonych kolejek jako kod WR1Z (DEFLATE + Base64URL) lub WR1J (krótszy nieskompresowany Base64URL, także gdy przeglądarka nie obsługuje kompresji). Import pokazuje podgląd i wymaga potwierdzenia; kolizje nazw dostają sufiks. Import plików JSON usunięto w 0.3.10. Kod nie jest szyfrowany; zawiera nazwy i kryteria kolejek.
- Profil demo „Wikipedysta (bez uprawnień)” pozwala przeglądać kolejkę i zapisywać własne filtry bez operacji na zgłoszeniach. W pilotażu serwerowym dostęp nadal wymaga zaproszenia (WR_PILOT_USERS); zaproszone konta bez prawa review mają odczyt i osobiste kolejki. Serwer ponownie sprawdza prawo review przed każdą operacją na zgłoszeniach i pominięciach. Lokalne profile są symulacją, nie uwierzytelnieniem.
- Porównanie: zmienione fragmenty (domyślnie), cały artykuł (obie kolumny) oraz edycja po edycji z publicznym opisem, autorem, datą i rozmiarem. Historia wersji pobierana na żądanie, sprawdzana pod kątem ciągłości (limit 5000 wersji), a wybrana para porównywana osobno. Widok wizualny nadal porównuje tekst wyrenderowany, nie pełne formatowanie; natywny diff Wikipedii dostępny przez odnośnik. Demo ma fikcyjne wersje pośrednie. Przejrzenie i wycofanie w demo nadal dotyczą całego oczekującego zakresu, nie pojedynczej oglądanej edycji.
- Aktualizacja bez zmian schematu bazy. Rzeczywiste edycje Wikipedii nadal wyłączone.

## Zmiany w 0.3.8

- Wszystkie kolejki pomocy w statystykach otwierają się w nowej karcie. Nowa karta zachowuje zakres kolejki i profil lokalny; nie zmienia aktywnych zapisanych filtrów innych kart. Na serwerze korzysta z istniejącej sesji logowania.

## Zmiany w 0.3.6

- Filtr Problemy: Żadne (brak aktywnych zgłoszeń), Wszystkie (bez ograniczenia), Wybrane (OR między wybranymi rodzajami). Zmiana działa od razu; usunięcie ostatniego rodzaju wraca do Wszystkie. Inne kryteria nadal obowiązują. Dawne zapisane filtry statusu zachowują działanie i są widoczne jako dodatkowy warunek przy edycji; kolejki trudnych zmian dostępne z panelu statystyk.
- Kliknięcie tytułu rozwija porównanie; można je ukryć. Pobieranie porównania w trybie rzeczywistym pozostaje na żądanie.
- Wycofanie w demo: dziesięć kompaktowych przycisków, w tym odrębne Brak źródeł, Niewiarygodne źródła, Gen SI i Niekonsekwencja, oraz edytowalny opis z liczbą zmian i identyfikatorem wersji. Inny powód wymaga opisu. Opis zapisywany w lokalnej bazie demo, bez wiadomości do autora i bez edycji Wikipedii. Dawne decyzje o źródłach pozostają oddzielną historyczną kategorią. Kolumna opisu zostanie dodana automatycznie do lokalnej bazy SQLite.
- Powiadamianie autora przy zgłoszeniu problemu pozostaje dostępne jako projekt wiadomości.

Przed aktualizacją zatrzymaj aplikację, wykonaj kopię folderu i zachowaj bazy SQLite. Testy: `py -m unittest discover -s tests -q`. Wersja nadal nie wykonuje edycji Wikipedii.

**Najpierw przeczytaj [TOOLFORGE.md](TOOLFORGE.md)**. Wersja serwerowa jest w `server.py`, synchronizacja w `sync_queue.py`. Nadal można uruchomić lokalne demo przez `py app.py --demo`. Lokalny prototyp nie wymaga zależności serwerowych. Poniżej historyczna instrukcja lokalnej wersji 0.2.2.

# WikiReview PL 0.2.2

Lokalny prototyp społecznościowej kolejki zmian do przejrzenia w polskojęzycznej Wikipedii. Nie zmienia treści Wikipedii ani statusów FlaggedRevs.

## Uruchomienie

Wymagany jest Python 3.10 lub nowszy. W trybie domyślnym nie trzeba instalować dodatkowych bibliotek. Opcjonalny tryb certifi wymaga pakietu certifi. Rozpakuj ZIP, otwórz terminal w katalogu `wikireview-0.1`.

Windows (PowerShell):

```powershell
py app.py --demo
```

macOS / Linux:

```sh
python3 app.py --demo
```

Otwórz w przeglądarce http://127.0.0.1:8000. Serwer kończy pracę po Ctrl+C w terminalu. Jeśli port 8000 jest zajęty, dodaj `--port 8001` i otwórz odpowiedni adres.

## Błąd SSL / HTTPS (Windows)

Sprawdź poprawność daty, godziny i aktualizacje Windows. W trybie domyślnym Python korzysta z własnej domyślnej konfiguracji zaufania. Jeśli otrzymujesz `CERTIFICATE_VERIFY_FAILED`, możesz użyć aktualnego publicznego zestawu CA z certifi:

```cmd
py -m pip install --upgrade certifi
py app.py --certifi --check-connection
py app.py --certifi
```

Test połączenia pobiera tylko informacje o witrynie i nie uruchamia serwera lokalnego ani nie zapisuje bazy. Możesz również sprawdzić konfigurację domyślną: `py app.py --check-connection`. Weryfikacja certyfikatu i nazwy hosta pozostaje włączona w obu trybach. Certifi nie naprawi wygasłego certyfikatu serwera lub błędnej daty. Jeśli sieć używa firmowego proxy z prywatnym CA, certifi może nie ufać temu proxy; skonsultuj konfigurację z administratorem. Nie wyłączaj weryfikacji HTTPS ani zabezpieczeń antywirusa. Jeśli instalacja certifi sama kończy się błędem SSL, nie używaj obejść typu `--trusted-host`.

## Pierwsze testy (bez internetu)

0. Kliknij **Porównaj wersje**, sprawdź różnice w widoku wizualnym lub wikikodzie; artykuł otwórz w nowej karcie.
1. Kliknij **Dodaj problem → Problemy z WER** przy przykładowym artykule. Wybierz Tak lub Nie w pytaniu o poinformowanie autora. Anuluj nie zapisuje zgłoszenia.
2. Zmień profil w prawym górnym rogu na **Redaktor B**.
3. Kliknij **Potwierdzam problem** lub **Nie potrafię rozwiązać**. Obie reakcje potwierdzają problem, ale tylko druga deklaruje brak możliwości rozwiązania. Możesz zmienić reakcję drugim przyciskiem lub kliknąć „Cofnij reakcję”. Profil autora nie może potwierdzić własnego zgłoszenia.
4. Wpisz `Transport` jako kategorię, wybierz głębokość 2 i kliknij Filtruj. Dodanie wykluczenia `Tramwaje` zawęzi wyniki.
5. Zapisz kilka filtrów pod własnymi nazwami, zaznacz je (stosują się automatycznie). Głębokość jest wspólna dla kategorii i wykluczeń w obrębie pojedynczego filtra.
6. Dodaj opcjonalny komentarz, obejrzyj historię, oznacz problem jako rozwiązany.

## Rzeczywiste dane Wikipedii

Zatrzymaj demo (Ctrl+C) i uruchom `py app.py` (Windows) lub `python3 app.py` (macOS/Linux). Potrzebne jest połączenie z internetem. Domyślnie pobierana jest próbka 50 artykułów. Wybierz „Cała kolejka”, aby pobrać wszystkie artykuły z wcześniej przejrzaną wersją przez `generator=oldreviewedpages` i kontynuacje API aż do końca. Pierwsze pełne pobranie może trwać dłużej, a liczby są migawką, nie stanem w czasie rzeczywistym. Interfejs wyświetla po 40 pozycji. Przejście do innej grupy to przegląd listy, nie pominięcie; przejście do następnego artykułu w toku pracy pozostaje związane z działaniem redaktora.

Kategorie i wykluczenia działają do głębokości 3, z limitem 300 zapytań na rozwinięcie drzewa (w razie przekroczenia wybierz węższą kategorię). Ukryte kategorie są pomijane. Cache kolejki: 10 minut; odświeżanie ręczne pomija cache kolejki i drzewa kategorii. Automatyczna synchronizacja jest opcjonalna i działa tylko przy widocznej karcie bez otwartego porównania, formularza lub projektu wiadomości. W razie błędu nie prezentuje niepełnej kolejki jako pełnej. Dane porównań są buforowane w pamięci, nie na dysku. Pobieranie szczegółów pokazuje publicznie dostępnych autorów analizowanych wersji, bez zapisywania ich w bazie. Do publicznego wdrożenia ustaw prawdziwy kontakt opiekuna przez zmienną `WIKIREVIEW_CONTACT` zgodnie z polityką User-Agent Wikimedia.

„Porównaj wersje” pobiera rzeczywisty wikikod oraz HTML obu dokładnych wersji za pomocą `action=query` i `action=parse`. Wizualny porównuje tekst wyrenderowany przez MediaWiki, ale nie jest pełnym silnikiem VisualEditor: może nie wykryć zmian linków, ilustracji, formatowania lub szablonów. Pełną analizowaną wersję i natywne porównanie wizualne można otworzyć w Wikipedii w nowej karcie. Wikikod jest rzeczywisty; różnice oblicza lokalny algorytm, który przy bardzo dużych fragmentach może oznaczyć większy blok jako zmieniony. W demo treści nadal są fikcyjne. Zgłoszenia są przypisane do trójki pageid, rev, stable; po zmianie wersji stare zgłoszenia pojawiają się w historii innych wersji i nie są automatycznie przenoszone. Jeżeli artykuł przestanie być w kolejce, nie będzie wyświetlany; automatyczne zamykanie zgłoszeń w bazie i archiwum wszystkich zgłoszeń są jeszcze do wykonania.

Przyciski Przejrzyj, Przejrzyj i przejdź do artykułu oraz Wycofaj są wyłączone w trybie rzeczywistym. Zmiany wykonuj bezpośrednio w Wikipedii, a potem odśwież kolejkę. WikiReview nie wysyła wiadomości do autorów. Profile lokalne nie są kontami Wikimedia.

Testy 0.2: odpowiedzi API symulowane, w tym 620 artykułów i kontynuacja, błędna wersja, odświeżanie, sanitacja HTML i blokada zapisów. Bezpośrednie połączenie z pl.wikipedia.org nie było dostępne w środowisku testowym; sprawdź na swoim komputerze. Nie testowano wydajności rzeczywistej pełnej kolejki.

## Zapis i ograniczenia

- Bazy `demo.sqlite3` oraz `wikireview.sqlite3` są rozdzielone. Powstają przy pierwszym uruchomieniu, zachowują dane po restarcie. Ich usunięcie resetuje odpowiedni tryb.
- Profile A/B/C symulują użytkowników, nie są kontami Wikimedia. Nie zapewniają rzeczywistej autoryzacji. Nie udostępniaj tej wersji w internecie. Serwer jest związany z adresem loopback.
- Zgłoszenia można potwierdzać niezależnie, raz na profil. Autor nie potwierdza własnego zgłoszenia. Cofnięcie zachowuje wpis w dzienniku zdarzeń, ale ukrywa wycofane zgłoszenie z kolejki.
- Oznaczenie problemu jako rozwiązany dotyczy tylko lokalnego zgłoszenia. To nie jest zatwierdzenie edycji Wikipedii.
- Zapisane filtry są lokalne, bez powiadomień. Historia zdarzeń stanowi podstawę przyszłych statystyk; migawki całej kolejki nie są jeszcze zapisywane.
- Do wdrożenia publicznego: OAuth, autoryzacja, polityka prywatności i retencji, MariaDB, synchronizacja statusów, pełna kolejka, ograniczenie liczby żądań, moderacja, testy integracji, produkcyjny serwer HTTP. Integracja z Wargo dopiero po uzgodnieniu ze społecznością.

## Testy

`python3 -m unittest discover -s tests -v` lub `py -m unittest discover -s tests -v`.
Testy używają fikcyjnych danych i symulowanych odpowiedzi API; obejmują kontynuację API, cykle kategorii, filtrowanie, obserwacje, zgłoszenia, potwierdzenia, historię, cofnięcie i oddzielenie wersji. Rzeczywisty endpoint API zweryfikowano niezależnie, ale połączenia z uruchomionej aplikacji nie można było sprawdzić w środowisku tworzenia paczki (brak dostępu sieciowego).

Dokumentacja API:
- https://www.mediawiki.org/wiki/Extension:FlaggedRevs
- https://www.mediawiki.org/wiki/API:Categorymembers
- https://www.mediawiki.org/wiki/API:Continue

## Struktura

`app.py` – lokalny serwer, klient API, SQLite i logika; `templates/index.html` – interfejs; `static/` – CSS i JS; `tests/` – testy. Własny kod: AGPL-3.0-or-later (plik LICENSE); wyodrębnione dane gadżetów: CC-BY-SA-4.0. Zob. THIRD_PARTY_NOTICES.md. Repozytorium będzie wskazane po publikacji.

## Zapisane filtry (0.1.4)

Ustaw kryteria, wpisz nazwę i kliknij „Zapisz filtr”. Kliknięcie nazwy stosuje jeden filtr; zaznaczenie kilku pól automatycznie łączy wyniki (LUB między filtrami, I wewnątrz filtra), bez duplikatów. Maksymalnie 10 aktywnych filtrów. „Odznacz wszystkie” od razu przywraca kolejkę bez filtrów tematycznych; odznaczenie ostatniej kolejki również resetuje kryteria ręczne (sortowanie i zakres bez zmian), „Filtruj ręcznie” wraca do bieżących pól formularza. Sortowanie i zakres kolejki są wspólne. Edytuj ładuje kryteria do formularza, ponowny zapis pod tą samą nazwą aktualizuje filtr. Filtry i aktywny wybór są przechowywane w localStorage, oddzielnie dla profilu i trybu demo/realnego. Czyszczenie danych witryny może je usunąć. Stare obserwacje pozostają w bazie, ale nie są już używane przez interfejs ani automatycznie konwertowane.

Aktualizacja: zatrzymaj serwer, zrób kopię folderu programu i zastąp pliki `app.py`, `static/app.js`, `static/style.css`, `templates/index.html` (opcjonalnie README i tests). Nie usuwaj istniejących baz SQLite. ZIP nie zawiera baz użytkownika.

## Pasek decyzji (0.1.4)

- Przejrzyj usuwa artykuł z kolejki demo. Wycofaj wymaga wybrania powodu i potwierdzenia, po czym również usuwa go z kolejki demo. Obie decyzje są wyłącznie lokalne, trwale zapisane w osobnej tabeli demo. W trybie rzeczywistym przyciski są nieaktywne.
- Pomiń zwiększa zbiorczy licznik dla zakresu wersji, bez zapisywania nazwy profilu w tabeli pominięć, i przesuwa artykuł na koniec aktualnej listy. Kolejne kliknięcie jest zablokowane do odświeżenia strony lub zmiany profilu; to licznik działań, nie unikalnych osób.
- Wykrzyknik przy dacie oznacza co najmniej jeden aktywny problem w analizowanej wersji; znika po zamknięciu ostatniego.
- Przycisk przywracania obsłużonych artykułów usuwa jedynie decyzje demo, nie zgłoszenia i nie pominięcia.
- Migracja SQLite dodaje tabele bez usuwania dotychczasowych danych.

## Dwa rodzaje potwierdzeń (0.1.5)

- „Potwierdzam problem” nie oznacza braku umiejętności ani zobowiązania do naprawy.
- „Nie potrafię rozwiązać” również potwierdza problem i dodatkowo wskazuje potrzebę pomocy.
- Każdy profil ma jedną reakcję na zgłoszenie; zmiana reakcji nie podwaja licznika. Liczniki obu typów i ich suma są dostępne w danych zgłoszenia, a historia zachowuje zmiany.
- Przy pierwszym uruchomieniu istniejąca baza automatycznie otrzymuje kolumnę `kind`. Dotychczasowe potwierdzenia są przypisywane do drugiego typu, zgodnie z tekstem starego przycisku. Nie usuwaj plików SQLite przy aktualizacji.


## Wersja 0.1.6 – sześć obszarów usprawnień

1. **Wygoda pracy:** wybierz Wizualny lub Wikikod w demo; pełny artykuł otwiera się w Wikipedii. Widoki różnic pokazują zmienione wiersze z kontekstem. Zapisuje się ostatni tryb. Po akceptacji, wycofaniu lub pominięciu aplikacja może przejść do następnego artykułu (ustawienie domyślnie włączone). Losowość jest sposobem sortowania; poprzedni pozwala wrócić. Tryb ciemny jest opcjonalny. Linki Artykuł i Popraw artykuł otwierają prawdziwą Wikipedię w nowej karcie; fikcyjne identyfikatory demo nie są wysyłane do Wikipedii.
2. **Informacje:** rozmiar zmiany netto w bajtach, liczba edycji i autorów oraz potwierdzeń. Demo używa fikcyjnych danych i rozmiaru przykładowego wikikodu. W trybie rzeczywistym przycisk Pobierz szczegóły odczytuje publiczne metadane API; zwraca jedynie agregaty, nie zapisuje listy autorów. Brak lub niepełne dane oznacza „–”. Porównanie wersji w trybie rzeczywistym nadal otwiera Wikipedię. Ostrzeżenie o nowej wersji pojawia się po odświeżeniu, jeśli artykuł był widoczny w poprzednim wyniku. Nie ma jeszcze pełnej automatycznej synchronizacji.
3. **Kompaktowa kolejka:** kliknij tytuł, aby rozwinąć jeden artykuł; kolejne kliknięcie zwija poprzedni. Szczegóły zgłoszeń i porównanie są dostępne na żądanie. Usunięto deklaracje analizy.
4. **Kolejki:** zapisują minimalny wiek, minimalną liczbę pominięć, bezwzględny rozmiar zmiany netto i status zgłoszeń. Liczniki dotyczą pobranej kolejki (w 0.2 domyślnie pełnej); maks. 30 zapisanych, 10 aktywnych kolejek. Podpowiedzi kategorii pochodzą z pobranej próbki, w demo również z drzewa. Przyciski eksportu/importu przenoszą konfiguracje kodem Base64URL (bez historii czy kont). Import nie nadpisuje istniejących nazw. Filtry nadal są lokalne. W trybie rzeczywistym filtr rozmiaru pobiera rozmiary wersji przejrzanych w partiach do 50. Wartość nieznana nie pasuje do filtra rozmiaru.
5. **Skróty:** włącz Skróty klawiaturowe; A (potwierdzenie akceptacji demo), S (potwierdzenie akceptacji i otwarcie artykułu), D (okno wycofania), F (dodaj problem), Spacja (pomiń przy fokusie artykułu), V/K (widok demo); w panelach wyboru litery w nawiasach, strzałka w lewo (poprzedni), w prawo (pominięcie z potwierdzeniem), Esc (zamknięcie menu). Skróty nie działają w polach formularzy z wyjątkiem Esc. W trybie rzeczywistym operacje edycyjne pozostają nieaktywne. Usunięto ręczną akcję „Tag nieaktualny”; historyczne statusy pozostają w bazie. Zgłoszenia są nadal przypisane do dokładnego zakresu wersji; starsze trafiają do historii, nie są automatycznie uznawane za rozwiązane. Ponowne zgłoszenie przywraca aktywny status i zeruje aktualne potwierdzenia, zachowując historię.
6. **Statystyki:** rozwiń Statystyki i gdzie potrzebna jest pomoc? — zbiorcze liczby dotyczą bieżącej pobranej kolejki przed filtrowaniem, nie pełnej historii. Kliknij trudną kolejkę, aby zastosować jej kryteria. Pominięcia to działania, nie unikalni użytkownicy. Nie zbieramy logów żądań w serwerze lokalnym.

Aktualizacja zachowuje bazę SQLite i wcześniejsze filtry (nowe kryteria otrzymują neutralne wartości). Zachowaj folder i adres localhost/port, żeby utrzymać ustawienia przeglądarki. Moduł informacji zwrotnej dla autorów pozostaje w planie, nie w kodzie. Pełne porównania rzeczywistych wersji, kompletna kolejka, OAuth, publiczny hosting i historia statystyk nadal wymagają wdrożenia.

Testy: `py -m unittest discover -s tests -v` (25 testów). Dodatkowo sprawdzono interfejs Chromium offline przy użyciu lokalnej logiki i podstawionego transportu. Nawigacja przeglądarki do localhost była zablokowana przez środowisko testowe, a połączenie z prawdziwym API nie zostało potwierdzone.

## Wersja 0.1.7

- Siedem rodzajów problemów: Problemy z WER, Potrzebny ekspert, Błędy techniczne, Korekta językowa, Wątpliwości dotyczące neutralności, Potrzebna druga opinia, Inny problem. Przejrzyj zastępuje Zaakceptuj.
- Dawne Brak źródeł i Weryfikacja informacji są prezentowane pod WER; istniejące rekordy i historia pozostają bez zmian. Jeżeli oba istniały dla tej samej wersji, pozostają odrębnymi zgłoszeniami.
- Usunięto status gotowości do ponownego przejrzenia; stare zapisane filtry z tym statusem nie ograniczają już według niego wyników.
- Usunięto niezależny przycisk Następny; strzałka w prawo wymaga potwierdzenia pominięcia. Losowość jest sortowaniem. Przy zmianie profilu ręczne filtry są zerowane.
- Pominięcia w obrębie otwartej karty są pamiętane osobno dla każdego profilu; można cofnąć własne pominięcie w tej karcie przez godzinę, do restartu serwera. Token cofnięcia jest wyłącznie w pamięci, bez historii w bazie.

## Powiadamianie autora (0.1.8)

Po wyborze problemu pojawia się pytanie o poinformowanie autora. „Nie” zapisuje zgłoszenie bez wiadomości; „Tak” zapisuje zgłoszenie i otwiera edytowalny projekt wiadomości w bieżącej karcie; „Anuluj” niczego nie zapisuje. Projekt można skopiować, ale nie jest zapisywany w bazie ani wysyłany. W trybie rzeczywistym odnośnik do historii pomaga ręcznie ustalić właściwego autora; w demo treść dotyczy fikcyjnych danych. Nie ma jeszcze automatycznej identyfikacji odbiorcy, OAuth, wysyłki ani statystyk powiadomień. Przycisk dodawania problemu ma niebieskie obramowanie w obu motywach.

## 0.2.2 – przerwane połączenia

Domyślny zakres to 50 artykułów na potrzeby diagnostyki; pełny zakres pozostaje dostępny. W CMD widać postęp pobierania i ponowienia. Każde przejściowo nieudane zapytanie jest ponawiane maksymalnie trzy razy (odstępy co najmniej 5, 10, 20 s), zgodnie z Retry-After. Jeśli wymagany odstęp przekracza 60 s, pobieranie kończy się komunikatem zamiast długiego automatycznego oczekiwania. Zapytania są wykonywane pojedynczo, z przerwą co najmniej 1 s. Błędy certyfikatów i stałe błędy API nie są ponawiane. Wyczerpanie prób przerywa pobieranie, nie zapisuje częściowego wyniku jako pełnego. Nie ma wznawiania po zakończeniu pobierania błędem.

## 0.3.2 – przejrzenie i otwarcie artykułu

Nowy przycisk „Przejrzyj i przejdź do artykułu” wykonuje tę samą decyzję demo co „Przejrzyj”, a po jej powodzeniu otwiera rzeczywisty artykuł w nowej karcie. Nie edytuje Wikipedii. Jeśli przeglądarka zablokuje nową kartę, pojawi się odnośnik. W razie nieudanej decyzji karta nie zostanie otwarta na artykule. W trybie rzeczywistym przycisk jest nieaktywny, tak jak pozostałe operacje edycyjne.


## 0.3.3 – zbiorcze usprawnienia interfejsu

- Zachowano przycisk „Przejrzyj i przejdź do artykułu” z 0.3.2.
- Panel zgłoszenia ma dwie kolumny (40:60); komentarz i historia są po prawej, na wąskim ekranie pod informacjami. Historia jest zwinięta domyślnie, a po rozwinięciu ma przewijanie.
- Zamiast pełnego podglądu jest odnośnik „Otwórz artykuł w nowej karcie”; w demo prowadzi do prawdziwego artykułu, w trybie rzeczywistym do dokładnej analizowanej wersji. Nie rejestruje decyzji. Dawne ustawienie pełnego widoku przełącza się na Wizualny. API nie zwraca już pełnego HTML artykułu; nadal pobiera HTML obu wersji do porównania wizualnego.
- Powody wycofania mają postać kafelków, zachowują dotychczasowe wartości i wymagają osobnego potwierdzenia. Anulowanie nie zapisuje decyzji; ponowne otwarcie panelu resetuje wybór. Nie dodano pola opisu własnego powodu (dotychczasowe kategorie i baza bez zmian).
- Bez migracji bazy danych; zachowaj pliki SQLite oraz dotychczasowy adres lokalny. Edycje Wikipedii pozostają wyłączone.

## 0.3.4 – pozostałe artykuły autora

Przycisk w rozwiniętej karcie wyszukuje inne artykuły z nieprzejrzanymi edycjami wybranego autora w pobranej kolejce, niezależnie od filtrów tematycznych. Przy wielu autorach wybierz jednego. Powrót zachowuje dotychczasowe filtry. Nie jest to pominięcie ani przejrzenie. W demo autorzy są fikcyjni. W trybie rzeczywistym używamy publicznego API wkładu i weryfikacji zakresu wersji; wyniki mogą być częściowe (limity zapytań), a próbka nie obejmuje całej Wikipedii. Wyszukiwania nie trafiają do bazy; wyniki w pamięci są buforowane do 120 sekund, maksymalnie 16 wpisów.

## 0.3.6 – natychmiastowe stosowanie zapisanych filtrów

Zaznaczenie i odznaczenie kolejki natychmiast aktualizuje wyniki oraz zapis aktywnego wyboru. Usunięto przycisk „Zastosuj wybrane”. Odznaczenie ostatniej kolejki lub kliknięcie „Odznacz wszystkie” resetuje kryteria ręczne i kończy tymczasowe wyszukiwanie autora, ale zachowuje zakres i sortowanie. Zapisane definicje kolejek oraz dane zgłoszeń pozostają bez zmian. Podczas pobierania wyników pola wyboru są chwilowo nieaktywne.

### 0.3.8
- Osobne zakładki `/help` i `/stats` z głównej kolejki. Pomoc: liczba artykułów według aktywnego problemu, minimalna liczba potwierdzeń tego samego zgłoszenia i minimalny wiek nieprzejrzanych zmian; kafelki kategorii bezpośrednich ekspertów. Wyniki w nowych kartach.
- Powody wycofań: tabela czterech okresów; problemy: liczba zgłoszonych i zamkniętych, trzy okresy według daty zgłoszenia. Dawne decyzje demo bez daty tylko w sumie od początku.
- Demo: przejrzenie lub wycofanie zamyka aktywne zgłoszenia tej wersji, reset decyzji przywraca automatycznie zamknięte. Powiadomienia i edycje Wikipedii bez zmian.
- Archiwum rzeczywiste: zadanie `archive_stats.py` na Toolforge, dwie linie dziennych przejrzeń; wykres demo jest jawnie fikcyjną makietą i nie jest archiwizowany. Brak rejestru pokazujemy jako brak, nie zero. Wskaźniki kolejki są ostatnią udaną migawką dnia, nie dokładnym stanem o północy. Zob. TOOLFORGE.md.
