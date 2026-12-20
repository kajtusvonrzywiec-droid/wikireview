# WikiReview PL 0.3.21 — wdrożenie pilotażowe

**Status:** kandydat do wdrożenia, nie uruchomiona publicznie usługa. Testy WSGI na SQLite i symulowanym OAuth, nie na rzeczywistym MariaDB ani Wikimedia. Nie udostępniaj szeroko przed sprawdzeniem bezpieczeństwa, poprawności i retencji danych. Nie importuj fikcyjnych danych ani lokalnych zgłoszeń podpisanych fikcyjnymi profilami.

## 1. Konto i repozytorium

1. Zaloguj się na https://toolsadmin.wikimedia.org/ i uzyskaj członkostwo Toolforge. Instrukcja: https://wikitech.wikimedia.org/wiki/Help:Toolforge/Quickstart . Przygotuj klucz SSH, jeśli go nie masz. Nie udostępniaj prywatnego klucza.
2. Utwórz konto narzędzia, np. `wikireview-pl` (jeśli nazwa wolna). Przykładowy URL: `https://wikireview-pl.toolforge.org`. Nie jest to potwierdzenie dostępności nazwy.
3. Umieść zawartość katalogu `wikireview-0.3.21` w katalogu głównym publicznego repozytorium Git. Dołącz LICENSE (AGPL-3.0-or-later dla własnego kodu), THIRD_PARTY_NOTICES.md i katalog third_party/ (CC-BY-SA-4.0 dla oznaczonych danych). Sprawdź dokładne wersje i licencje zależności po zbudowaniu obrazu Toolforge. Nie publikuj plików baz, tokenów, kluczy ani konfiguracji prywatnej.

## 2. Baza ToolsDB

Zaloguj się SSH na `login.toolforge.org`, a następnie `become NAZWA_NARZEDZIA`. Wykonaj `sql tools`. W konsoli MariaDB:

```sql
SELECT SUBSTRING_INDEX(CURRENT_USER(), '@', 1);
-- zastąp CREDENTIALUSER rzeczywistym wynikiem
CREATE DATABASE CREDENTIALUSER__wikireview CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;
EXIT;
```

W terminalu Toolforge ustaw `toolforge envvars create WR_DB_NAME CREDENTIALUSER__wikireview`. Aplikacja używa systemowych `TOOL_TOOLSDB_USER`, `TOOL_TOOLSDB_PASSWORD`. Jeśli nie są dostępne, obsługuje `WR_DB_USER`, `WR_DB_PASSWORD` lub plik `replica.my.cnf` przy montowaniu NFS. Tabele tworzone są przy uruchomieniu. Nie wyświetlaj sekretów w logach. Backup ToolsDB jest obowiązkiem opiekuna.

## 3. OAuth

https://meta.wikimedia.org/wiki/Special:OAuthConsumerRegistration/propose — zgłoś klienta OAuth **2.0**, poufnego (confidential), do identyfikacji użytkownika (User identity verification only), bez danych email i bez praw edycji. Nie wybieraj owner-only. Callback: `https://NAZWA_NARZEDZIA.toolforge.org/oauth/callback` (dokładnie, bez końcowego ukośnika, bez opcji prefix). Dodaj link do repozytorium i opis narzędzia. Do czasu akceptacji inni użytkownicy mogą nie móc się logować. Zapisz identyfikator klienta i sekret wyłącznie w bezpiecznej konfiguracji Toolforge.

```sh
toolforge envvars create WR_ORIGIN https://NAZWA_NARZEDZIA.toolforge.org
toolforge envvars create WR_CLIENT_ID
toolforge envvars create WR_CLIENT_SECRET
toolforge envvars create WR_PILOT_USERS
toolforge envvars create WIKIREVIEW_CONTACT
```

Wartości wprowadzaj w ukrytym promptcie. `WR_PILOT_USERS` to dokładne nazwy kont Wikipedii rozdzielone `|`, na początek tylko Twoje konto. `WIKIREVIEW_CONTACT`: publiczny adres strony projektu lub kontakt do opiekuna dla User-Agent. Sekretu nie wklejaj do czatu, komendy z argumentem ani repozytorium. Do aktualizacji listy uczestników potrzebny restart webservice.

## 4. Budowa, uruchomienie i synchronizacja

Z konta narzędzia:

```sh
toolforge build start URL_PUBLICZNEGO_REPOZYTORIUM
toolforge webservice buildservice start --mount=none
```

Po udanym buildzie uruchom jedno zadanie synchronizacji, zastępując `NAZWA` nazwą konta narzędzia:

```sh
toolforge jobs run sync-first --image tool-NAZWA/tool-NAZWA:latest --command sync --wait 3600 --mount=none
```

Po sprawdzeniu poprawności pierwszej migawki ustaw harmonogram, na początek godzinny:

```sh
toolforge jobs run sync-hourly --image tool-NAZWA/tool-NAZWA:latest --command sync --schedule '@hourly' --timeout 3600 --mount=none
```

Skontroluj `toolforge jobs list`, `toolforge jobs logs sync-hourly`, `toolforge webservice buildservice logs -f`. Wywołanie `/healthz` potwierdza dostępność procesu, nie poprawność danych. `Odśwież kolejkę` pobiera istniejącą migawkę z bazy, nie uruchamia pełnego pobierania z Wikipedii. Data migawki jest widoczna w UI. W razie błędu pozostaje ostatnia pełna migawka. Zmiany po jej wykonaniu będą widoczne dopiero po następnej udanej synchronizacji. Jeśli synchronizacja trwa długo, dostosuj timeout i częstotliwość na podstawie pomiarów oraz zasad API.

## 5. Weryfikacja przed szerszym dostępem

- Zaloguj się, sprawdź nazwę konta, spróbuj wylogowania.
- Porównaj liczebność i kilka wersji z natywną kolejką Wikipedii; zweryfikuj pełne pobranie i kolejne odświeżenie.
- Dodaj drugie uprawnione konto do pilotażu i sprawdź wspólne zgłoszenia, pominięcia i prywatne kolejki. Eksport/import kodem WR1 zachowuje definicje filtrów, nie historię fikcyjnych użytkowników. Po aktualizacji 0.3.11 wykonaj pełną synchronizację, aby uzupełnić nowy stan cache.
- Zweryfikuj brak edycji Wikipedii z aplikacji. Przyciski Przejrzyj, Przejrzyj i przejdź do artykułu oraz Wycofaj pozostają nieaktywne, powiadomienia to projekty wiadomości.
- Przed publicznym uruchomieniem: sprawdzenie MariaDB i OAuth na żywo, ograniczenia wydajności i obciążenia API, polityka prywatności z kontaktem, retencja/usuwanie zgłoszeń, kopie zapasowe. Na razie historyczne zgłoszenia nie są automatycznie usuwane. Nazwy kont w historii nie są automatycznie aktualizowane po zmianie nazwy; prywatne kolejki są przypisane do stabilnego identyfikatora centralnego. Sesje i możliwość cofania pominięcia są w RAM jednego procesu i znikają po restarcie. Nie zwiększaj liczby workerów ani replik bez zmiany mechanizmu sesji/koordynacji. Rozwijanie kategorii i podglądy nadal wymagają zapytań API w trakcie pracy; ich limity i czas odpowiedzi wymagają pomiaru. Dostępny jest eksperymentalny tryb przyrostowy z trwałym kursorem, ale wymaga porównania z pełnymi migawkami na plwiki przed zmianą harmonogramu. Nie ma jeszcze trwałego wznawiania częściowo wykonanego skanu. Migawka jest kompletna w sensie zakończonej paginacji, nie jest atomowym stanem Wikipedii z jednej chwili.

## Źródła
- https://wikitech.wikimedia.org/wiki/Help:Toolforge/Quickstart
- https://wikitech.wikimedia.org/wiki/Help:Toolforge/Build_Service
- https://wikitech.wikimedia.org/wiki/Help:Toolforge/ToolsDB
- https://wikitech.wikimedia.org/wiki/Help:Toolforge/Envvars
- https://wikitech.wikimedia.org/wiki/Help:Toolforge/Running_jobs
- https://www.mediawiki.org/wiki/OAuth/For_Developers#OAuth_2.0
- https://www.mediawiki.org/wiki/API:Users

## Statystyki i archiwizacja (0.3.8)
Po przebudowaniu obrazu dodaj zadanie (zastąp NAZWA nazwą narzędzia):

```sh
toolforge jobs run archive-stats --image tool-NAZWA/tool-NAZWA:latest --command archive --schedule '15 * * * *' --timeout 3500 --mount=none
```

Zadanie uzupełnia poprzednie zakończone dni (do 7 dni wstecz) i odświeża dzisiejszy licznik. Granice dni są w strefie Europe/Warsaw, niezależnie od UTC harmonogramu. Dane kolejki pochodzą z ostatniej udanej synchronizacji danego dnia (nie jest to dokładny stan 23:59:59). Zachowujemy datę migawki; brak synchronizacji nie jest zerem. Rejestr liczy ręczne oznaczenia w przestrzeni głównej według typów approve, approve2, approve-i, approve2-i; wymaga potwierdzenia na plwiki. W pilotażu rzeczywiste przejrzenia i wycofania w WikiReview są wyłączone. Przed włączeniem edycji trzeba podłączyć potwierdzone operacje do dziennych liczników i zweryfikować zgodność z rejestrem (bez podwójnego zliczania). Statystyki demo nie są wysyłane. Nie ma jeszcze przywracania historycznej migawki kolejki po awarii. Brak danych spoza ostatnich 7 dni można uzupełnić osobnym zadaniem po weryfikacji. Pierwszy dzień rejestru obejmuje cały dzień kalendarzowy.

Synchronizacja zamyka zgłoszenia, gdy API potwierdzi stabilną wersję co najmniej tak nową jak zgłoszona oraz przynależność zgłoszonej wersji do tej samej strony. Nie zamyka zgłoszeń tylko z powodu zniknięcia artykułu z kolejki. Zamknięcie administracyjne po przejrzeniu nie jest gwarancją naprawienia niedoskonałości artykułu.

## Uprawnienia w 0.3.11

Lista WR_PILOT_USERS obejmuje zaproszone konta, również wikipedystów bez prawa `review`. Mogą oni odczytywać kolejkę i zapisywać własne filtry, ale endpoint `/api/action` wymaga prawa `review` sprawdzanego na nowo przy każdej operacji. Nadal nie ma rzeczywistych przejrzeń ani wycofań. OAuth i MariaDB wymagają weryfikacji na Toolforge.

## Optymalizacje 0.3.11

Domyślny proces `sync` nie zmienia trybu synchronizacji. Po pomiarach oraz porównaniu wyników przyrostu z pełnym skanem można testowo uruchomić `python sync_queue.py --incremental` (konfigurowalny `--full-interval` w sekundach, domyślnie 86400 wyłącznie jako parametr testowy, nie ustalony limit produkcyjny). Najpierw wykonaj pełną synchronizację, następnie przyrost; testuj edycję, przejrzenie, cofnięcie przejrzenia, usunięcie, przeniesienie, ukrycie i kategorię. Nie uruchamiaj niezależnych harmonogramów modyfikujących tę samą migawkę. Zadania synchronizacji i archiwizacji współdzielą blokadę; jeśli zadanie nie uzyska blokady, następne uruchomienie ponowi pracę.

Baza tworzy dodatkowe tabele cache, kursora i krótkotrwałej deduplikacji rejestru. Wykonaj kopię przed migracją. SQL MariaDB wymaga jeszcze rzeczywistej próby na ToolsDB. Podstawowe metryki są per proces i nie są publikowane w pilotażu. Patrz PERFORMANCE.md.

## Analiza podobieństwa (0.3.12)

Endpoint `/api/similarity` działa tylko dla zalogowanych uczestników pilotażu i zakresu obecnego w migawce; jest operacją odczytu. Nie wymaga nowych zakresów OAuth ani migracji schematu. Wyniki i ograniczone fragmenty tekstu pozostają w RAM jednego procesu, z ponowną kontrolą dostępności przy odczycie. Nie loguj odpowiedzi ani zapytań per użytkownik. Jeden aktywny proces analityczny na instancję aplikacji, bez kolejki zadań w tle; zachowaj dotychczasowe ograniczenie replik/workerów. Ustawienia i limity są pilotażowe, niepotwierdzone na plwiki. Szczegóły: [SIMILARITY.md](SIMILARITY.md). Przed pilotażem zweryfikuj liczbę wywołań, czas p95, reakcję na ukrycie wersji, kompletność tagów i fałszywe alarmy.

## Osobista kolejka próśb o pomoc (0.3.13)

Tabele `help_users`, `help_requests`, `help_quota` i indeksy tworzą się automatycznie. Konta pojawiają się w katalogu po zalogowaniu OAuth, jeżeli mają prawo review, są dopuszczone do pilotażu i przyjmują prośby. Kluczem tożsamości jest stabilny identyfikator OAuth, nie nazwa konta. `/api/help-action` wymaga sesji, poprawnego Origin i tokenu CSRF; nadawca nie może podszyć się pod inne konto. Własną prośbę można odrzucić również po utracie uprawnienia review. Nie są wysyłane powiadomienia na Wikimedia. Przetestować dwie rzeczywiste sesje, uprawnienia, współbieżne zapisy MariaDB, wyłączenie próśb i zamknięcie zgłoszenia po synchronizacji. Dane lokalne i demo nie mogą trafić do produkcji. Zob. `HELP_REQUESTS.md`.

## Nowe strony (0.3.15)

Po sprawdzeniu dostępności generatora `unreviewedpages` i kosztu pełnej kolejki, włącz `--include-new` w istniejącym zadaniu synchronizacji (również przy ewentualnym `--incremental`). Nowe strony są synchronizowane pełnym skanem niezależnie od trybu kolejki zmian; nie uruchamiaj drugiego konkurencyjnego zadania. Bez nowej migawki panel zgłosi brak danych. Wymaga testów na Toolforge/MariaDB. Zapis `stable=0` nie jest wysyłany jako identyfikator rewizji do API. Operacje edycyjne pozostają zablokowane.


## Brudnopis (0.3.16)

Formularz działa tylko w demo. Nie dodano uprawnień OAuth ani operacji zapisu. Zob. `DRAFT_MOVE.md`.

## EK/DNU i statystyki (0.3.17)

Migracja addytywna tworzy tabelę triage_events oraz indeksy. Zadanie archive_stats.py sprawdza najwyżej 20 nierozstrzygniętych rzeczywistych zgłoszeń na uruchomienie, obecnie żadnego (zapis do Wikipedii jest wyłączony). Nie importuj demo. Nie włączaj operacji zapisu przed testami OAuth, zgodności reguł i walidacji na rzeczywistych danych. Zob. DELETION.md.

## Współpraca i charakter zmian (0.3.18)

Tabele i indeksy wr_later, wr_expertise, wr_report_owner, wr_triage_owner tworzą się addytywnie. Sygnał obecności jest dobrowolny, nietrwały, przechowywany jedynie w RAM jednego procesu. Nie uruchamia pobierania artykułów i nie blokuje ich sprawdzania przez innych. Zachowaj jeden worker/instancję aż do wprowadzenia rozproszonej koordynacji. Analiza strukturalna uruchamia się tylko po otwarciu zakresu, wykorzystuje dotychczasowy mechanizm autoryzacji i publiczne API; bez Lift Wing, bez automatycznych edycji. Eksperci deklarują zainteresowania, nie uprawnienia. Testy SQLite z symulowanym OAuth i lokalny HTTP zakończyły się powodzeniem, rzeczywiste OAuth i MariaDB nadal wymagają sprawdzenia. Szczegóły: COLLABORATION.md.

## 0.3.19: prywatność i backup
Zob. [BACKUP.md](BACKUP.md) oraz [PRIVACY_OPERATIONS.md](PRIVACY_OPERATIONS.md). Nie ustawiaj WR_PUBLIC_HELP_NOTES ani WR_RETENTION_APPLY przed uzgodnieniem warunków. WR_TECH_ADMINS to lista kont opiekunów (rozdzielona |) będących równocześnie zaproszonymi uczestnikami. Panel /technical jest wyłącznie odczytowy i nie daje dostępu do plików backupu. Przed uruchomieniem prawdziwych kont zakończ ocenę formalną i zweryfikuj konfigurację.
