# Kopie zapasowe 0.3.19

**Stan:** szyfrowanie, rotacja i próbne odtwarzanie działają na lokalnej SQLite; serwerowy wariant MariaDB wymaga próby na Toolforge. Nie ma automatycznej wysyłki do zewnętrznego dostawcy, ponieważ miejsce i zasady transferu nie są ustalone. Nie wprowadzaj prawdziwych danych do testów.

## Zakres i bezpieczeństwo
- Jedna spójna migawka tabel aplikacji (zgłoszenia, wydarzenia, potwierdzenia, kolejki, filtry, prośby, statystyki, specjalizacje, właściciele, znaczniki retencji). Na ToolsDB można odczytać z repliki; może być opóźniona.
- Brak bieżącej migawki, cache, tokenów, sekretów OAuth, historii obecności. Dane demo wyłącznie w lokalnym trybie z --include-demo. Używaj osobnych prywatnych katalogów dla odrębnych instalacji i demo.
- JSON kompresowany gzip oraz szyfrowany AES-256-GCM świeżym kluczem dla każdej kopii. Klucz kopii szyfrowany RSA-OAEP/SHA-256 (RSA 3072 bit). Uwierzytelniony nagłówek, kontrola SEMANTYCZNA po odszyfrowaniu. Nie zapisujemy krótkotrwałego licznika limitów próśb. Nie tworzymy jawnego pliku SQL ani zawartości w logach. Podpisanie autentyczności nie jest wdrożone: publiczny klucz umożliwia tworzenie zaszyfrowanych plików, więc magazyn musi mieć kontrolę zapisu.
- Klucz prywatny szyfrowany hasłem, przechowywany poza Toolforge i poza magazynem kopii. Utrata klucza/hasła uniemożliwi odtworzenie. Zachowaj niezależną bezpieczną kopię klucza; nigdy nie umieszczaj go w repozytorium.
- Katalog prywatny (Linux 0700, pliki 0600; na Windows stosuj prywatne ACL). Atomowa publikacja kopii i kontrola odczytu pliku. Rotacja wyłącznie plików danego formatu, starszych niż 30 dni, po pomyślnym zapisie; ostatnia kopia nigdy nie kasowana. Nie mylić tego ze zdalną retencją.
- Ograniczenie pilotażowe 64 MiB nieskompresowanego eksportu; jeśli zostanie przekroczone, przerwij operację zamiast tworzyć częściową kopię. Limit wymaga pomiaru na rzeczywistej bazie; algorytm ma porcje 250 wierszy i robi szyfrowanie w pamięci, nie skalujemy tego bez pomiarów.
- panel /technical (serwer tylko konta jawnie wskazane w WR_TECH_ADMINS i dopuszczone do pilotażu): liczba plików, ostatni plik, rozmiar, ostrzeżenie o braku/ wieku >36 h. Nie informuje, że kopia jest sprawdzona, jeśli nie wykonano odtworzenia. Nie ujawnia ścieżki, klucza ani treści. Opcjonalnie dodaj `--receipt backup-test.json` do polecenia restore-test po wykonaniu testu SQLite i umieść ten mały plik potwierdzenia w katalogu kopii; panel pokaże datę odnotowanego testu. To nie jest potwierdzenie odtworzenia MariaDB. Brak automatycznego maila w aplikacji; Toolforge może powiadomić o błędzie zadania (--emails onfailure, rzeczywistą dostawę przetestować).

## Lokalny test (Windows)
W katalogu aplikacji po uruchomieniu demo i utworzeniu bazy:
```powershell
py -m pip install -r requirements.txt
py backup_wr.py keygen --private C:\prywatny-katalog\wr-private.pem --public C:\prywatny-katalog\wr-public.pem
py backup_wr.py create --sqlite demo.sqlite3 --directory C:\prywatny-katalog\wr-demo-backups --public C:\prywatny-katalog\wr-public.pem --include-demo
py backup_wr.py status --directory C:\prywatny-katalog\wr-demo-backups
py backup_wr.py restore-test C:\prywatny-katalog\wr-demo-backups\NAZWA.wrb --private C:\prywatny-katalog\wr-private.pem --target C:\prywatny-katalog\restore-test.sqlite3
```
Wskaż istniejący prywatny katalog na klucze i nazwę nowej, nieistniejącej bazy testowej. Hasło wpisujesz w ukrytym promptcie. Odtworzenie weryfikuje uwierzytelnienie szyfru, format, klucze obce i integralność SQLite. Sprawdź raporty, liczniki, kolejki i statystyki, po czym bezpiecznie usuń testową bazę, która jest jawna. **Nie podmieniaj działającej bazy.**

## Toolforge: po uzgodnieniu magazynu
1. Wygeneruj klucze poza Toolforge. Umieść na Toolforge jedynie publiczny klucz w prywatnym katalogu. Zdefiniuj WR_BACKUP_PUBLIC_KEY (ścieżka) oraz WR_BACKUP_DIR (prywatny katalog dostępny dla zadania). Nie umieszczaj folderu w publicznej ścieżce webservice.
2. Jeśli używasz NFS jako bufora, nie traktuj go jako docelowej kopii. Uzgodnij oddzielny magazyn poza Toolforge. Po zatwierdzeniu dostawcy skonfiguruj bezpieczny automatyczny transfer zaszyfrowanych plików (np. zaufany serwer pobierający SFTP), weryfikację integralności, retencję 30 dni, ograniczone uprawnienia i alerty. Nie kopiuj danych do nieuzgodnionej usługi. Jeśli docelowy magazyn jest niedostępny, alert powinien dotyczyć również transferu, nie tylko powstania pliku lokalnego.
3. Po sprawdzeniu instrukcji aktualnej wersji Toolforge, zbudowaniu obrazu i skonfigurowaniu prywatnego katalogu (montowanie NFS tylko gdy potrzebne), wykonaj próbę:
```sh
toolforge jobs run backup-test --image tool-NAZWA/tool-NAZWA:latest --command backup --mount=all --wait 3600
```
4. Sprawdź opóźnienie repliki, czas i wielkość wykonania kopii, log oraz odtworzenie w osobnej bazie testowej. Następnie ustaw zadanie:
```sh
toolforge jobs run backup-daily --image tool-NAZWA/tool-NAZWA:latest --command backup --mount=all --schedule '@daily' --timeout 3600 --emails onfailure
```
NAZWA to rzeczywiste konto narzędzia. Nie uruchamiaj konkurujących zadań backupu dotyczących tego samego katalogu. @daily nie oznacza zawsze północy. Gdy migawka repliki opóźniona, RPO przekracza 24h.
5. Odtworzenie produkcyjne MariaDB wymaga osobnej próby i procedury migracji (nie ma przycisku w aplikacji). Plan: zatrzymać zapisy, zweryfikować kopię, wczytać do osobnej, pustej bazy MariaDB z aktualnym schematem, zastosować zweryfikowane późniejsze usunięcia i retencję, sprawdzić statystyki, odświeżyć migawkę Wikipedii, dopiero przełączyć usługę. Nie importować SQLite demo do produkcji.

**Przywrócenie a prywatność:** operator utrzymuje odrębny, minimalny chroniony rejestr wykonanych usunięć i redakcji przez okres życia kopii oraz ponawia je przed uruchomieniem odtworzonego narzędzia. Nie ma jeszcze automatycznego mechanizmu odtwarzania tego rejestru ani realnego magazynu offsite; przed pilotażem z danymi osobowymi należy ustalić procedurę, miejsce i retencję rejestru. Przy usunięciu wymagającym bezzwłocznego zniszczenia kopii skontaktuj się z odpowiedzialnym administratorem.

Źródła: https://wikitech.wikimedia.org/wiki/Help:Toolforge/ToolsDB#Backups oraz https://wikitech.wikimedia.org/wiki/Help:Toolforge/Running_jobs#Creating_scheduled_jobs_(cron_jobs)
