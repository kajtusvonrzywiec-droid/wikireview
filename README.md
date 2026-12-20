## Licencja
Własny kod źródłowy WikiReview, wraz z testami i dokumentacją projektu, jest udostępniany na warunkach GNU Affero General Public License, wersja 3 lub (według wyboru odbiorcy) dowolna późniejsza wersja opublikowana przez Free Software Foundation (**AGPL-3.0-or-later**). Pełny tekst: [LICENSE](LICENSE). Wyjątki: dane pochodzące z gadżetów w `third_party/*.json` są na CC-BY-SA-4.0; zależności i treści Wikipedii zachowują własne licencje. Szczegóły: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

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
