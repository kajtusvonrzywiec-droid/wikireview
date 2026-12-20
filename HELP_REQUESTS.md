# WikiReview PL 0.3.13 — czekające na Twoją pomoc

## Zasady

Prośba jest dobrowolna, dotyczy konkretnego aktywnego zgłoszenia, nie samego artykułu ani użytkownika edytującego Wikipedię. O pomoc może poprosić dowolny uprawniony redaktor, również przy cudzym zgłoszeniu. Wyszukiwarka obejmuje tylko uprawnione, zarejestrowane konta WikiReview przyjmujące prośby. Domyślnie przyjmowanie jest włączone; można wyłączyć je w osobistej kolejce. Wyłączenie usuwa aktywne prośby i blokuje nowe. Ponowne włączenie nie przywraca wcześniejszych próśb.

W górnej nawigacji „Czekające na Twoją pomoc” pokazuje liczbę różnych artykułów. Kliknięcie otwiera niezależną kolejkę, bez zmiany filtrów głównych. W jednym wierszu listy artykułów przycisk „Wykreśl mnie” pozwala usunąć wszystkie własne prośby przy tym artykule, bez otwierania porównania (przy kilku prośbach wymaga potwierdzenia). Przy otwartym artykule odbiorca widzi każdą prośbę osobno nad porównaniem, z indywidualnym przyciskiem „Wykreśl mnie”. Wiadomość jest rozwijana na żądanie. Prośby przy innych zakresach wersji pozostają widoczne z odpowiednim opisem; nie przenosimy ich automatycznie na nowe zgłoszenie. Jeżeli artykuł nie jest obecny w migawce lub próbce, prośba nadal jest dostępna na liście pomocniczej, z identyfikatorem strony i możliwością wykreślenia. Licznik nie oznacza liczby nieprzeczytanych wiadomości.

Otwarcie, pominięcie, potwierdzenie i brak możliwości rozwiązania nie kończą prośby. Wykreślenie siebie nie jest reakcją na zgłoszenie i nie zwiększa licznika pominięć. Nadawca może cofnąć własną prośbę. Zamknięcie zgłoszenia usuwa wszystkie jego prośby, także w razie zamknięcia przez synchronizację. Ponowne otwarcie lub reset demo nie reaktywuje starych próśb. Dodatkowe funkcje nie blokują zwykłego przeglądania.

## Dane, uprawnienia, zasoby

- `help_wr.py`: addytywne tabele i indeksy, katalog kont, odczyt kolejki, sprawdzanie tożsamości i cykl życia próśb. SQLite lokalnie; wariant DDL MariaDB w centralnym serwerze. Tożsamość centralna oparta na `sub` OAuth, nie na parametrze klienta. Lokalnie tylko symulowane profile A/B/C oraz profil bez uprawnień.
- Nadawca i odbiorca widzą opcjonalny tekst, inni uczestnicy widzą jedynie osoby związane z aktywną prośbą. Wycofanie przez odbiorcę usuwa treść i pozostawia blokadę ponowienia przy tym zgłoszeniu aż do jego zamknięcia. Nie zapisujemy odmów do publicznej historii zdarzeń ani nie tworzymy rankingów. Usuwamy wpisy po zamknięciu problemu; rejestr kont i jeden licznik godzinny na konto zostają. Retencję kont należy uzgodnić przed wdrożeniem publicznym.
- Wstępne limity: maks. 5 aktywnych odbiorców na zgłoszenie, 20 nowych próśb na nadawcę w godzinie UTC i 100 aktywnych próśb przychodzących na odbiorcę. Nie są to limity wydajności wyznaczone pomiarami, tylko odwracalne zabezpieczenia antyspamowe do pilotażu. Wiadomość maks. 500 znaków. Wyszukiwanie zwraca maks. 15 wyników i odbywa się dopiero po otwarciu okna proszenia lub ręcznym wyszukaniu.
- Brak dodatkowego odpytywania Wikipedii i brak ciągłego pollingu próśb. Licznik odczytywany przy standardowym ładowaniu kolejki, lista aktywnych próśb do widocznych zgłoszeń pobierana zbiorczo. Możliwość wykreślenia bez aktualizacji Wikipedii. Weryfikacja uprawnienia osoby zapraszającej w trybie serwerowym korzysta z istniejącego sprawdzania prawa review; wykreślenie siebie nie wymaga tego odczytu API; katalog odbiorców używa ostatnio zweryfikowanego statusu, aktualizowanego przy logowaniu i zmianie uprawnień wykrytej podczas sesji.
- Układ: dwie krótkie linie po prawej stronie nagłówka (przycisk autora i ostrzeżenie), szczegóły w dialogu; kompaktowe odnośniki komentarza, historii i prośby po prawej stronie problemu. Na wąskim ekranie lub przy długich nazwach dopuszczamy zawijanie. Algorytm podobieństwa i jego cache bez zmian.

## Testowanie w demo

1. Zaloguj lokalnie jako Redaktor A, otwórz artykuł, dodaj problem, jeśli nie ma aktywnego zgłoszenia.
2. Rozwiń „Aktywne problemy”, kliknij „@ Poproś o pomoc”, wybierz Redaktora B, opcjonalnie wpisz wiadomość, zatwierdź.
3. Przełącz profil na Redaktor B. „Czekające na Twoją pomoc (1)” powinno prowadzić do artykułu. Otwórz go, sprawdź wiadomość i kliknij „Wykreśl mnie”. Sprawdź spadek licznika, brak zmiany pominięć i reakcji. Próba ponownego zaproszenia tego samego odbiorcy do tego samego zgłoszenia zostanie odrzucona.
4. W osobnej próbie sprawdź cofnięcie prośby przez nadawcę, zamknięcie problemu, zwykłe pominięcie, odświeżenie i restart. Sprawdź szeroki ekran i wąski ekran oraz tryb ciemny.

Wysyłanie powiadomień Echo, e-mail, edycje Wikipedii, deklaracje specjalizacji i masowe zaproszenia nie należą do tego wydania. Faktyczna praca z wieloma kontami na Toolforge wymaga wdrożenia i prób OAuth/MariaDB. Zwykła nawigacja Chromium do lokalnego hosta została zablokowana przez politykę środowiska; test interfejsu uruchomiono offline z prawdziwym lokalnym backendem HTTP przekazywanym przez most testowy. Tryb serwerowy sprawdzany na lokalnym WSGI/SQLite z symulowanym OAuth, nie na Toolforge.

### Wynik weryfikacji wydania

141/141 testów automatycznych (128 dotychczasowych + 13 nowych), poprawna składnia wszystkich skryptów JavaScript, migracja testowej bazy utworzonej rzeczywistą wersją 0.3.12 z zachowaniem zgłoszenia i pominięcia. Test Chromium offline z prawdziwym backendem HTTP: wyszukanie odbiorcy, dodanie prośby, zmiana profilu, osobista kolejka, wykreślenie przy zgłoszeniu i bez otwierania artykułu, szczegóły podobieństwa; bez błędów JS. Sprawdzono szerokości 1440, 1024 i 390 px: bez poziomego przewijania w badanym przykładzie, na komputerze ostrzeżenie około 21 px wysokości i nie wydłużało nagłówka. Nie testowano realnego Toolforge, OAuth ani MariaDB; układ dla innych długości treści i rzeczywistych danych wymaga dalszych prób.
