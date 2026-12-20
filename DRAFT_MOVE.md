# Przenoszenie do brudnopisu (0.3.16)

## Źródło i autorstwo

Wzorzec funkcjonalny: [move-to-sandbox 9.1](https://pl.wikipedia.org/w/index.php?title=MediaWiki:Gadget-move-to-sandbox.js&oldid=79985880), autorzy Beau, Wargo, Nux, Msz2001 i inni ([historia](https://pl.wikipedia.org/w/index.php?title=MediaWiki:Gadget-move-to-sandbox.js&action=history)). Strona źródłowa wskazuje CC BY-SA; zob. [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Formularz napisano od nowa na potrzeby WikiReview, bez kopiowania całego skryptu OOUI/mw.Api. Zachowano nazwy i kolejność przycisków; wiadomość i teksty zaleceń mają własne brzmienie. Informacja o źródle znajduje się także w zakładce O WikiReview. Od 0.3.21 etykiety i ich kolejność są zapisane w osobnym pliku `third_party/move_to_sandbox_labels.json` na CC-BY-SA-4.0; własna implementacja i przeredagowane komunikaty są na AGPL-3.0-or-later. Zob. THIRD_PARTY_NOTICES.md.

## Demo

W zakładce Nowe artykuły otwórz artykuł i wybierz Do brudnopisu (D). Formularz pokazuje fikcyjnego autora i proponuje podstronę `Wikipedysta:Autor/Tytuł`. Można zmienić cel i opis przeniesienia. Dziesięć przycisków w kolejności oryginału dodaje zalecenia do listy, z której tworzona jest edytowalna wiadomość. Skróty ASDFGZXCVB działają, jeśli włączono skróty i fokus nie jest w polu edycyjnym. Wielokrotne kliknięcie nie duplikuje zalecenia. Można wprowadzić własne zalecenie. Przycisk Odtwórz wiadomość z zaleceń aktualizuje ręcznie zmienioną wiadomość po potwierdzeniu.

Serwer sprawdza poprawność uproszczonego tytułu, uzasadnienie i obecność zaleceń w wiadomości, blokuje DNU oraz kolizję z wcześniej zarejestrowanym celem demo. W bazie lokalnej zapisuje się decyzja, opis, pierwsza kategoria zalecenia i docelowa nazwa (od 0.3.17 dodatkowo wszystkie kategorie w odrębnym rejestrze działań); wiadomości nie zapisujemy i nie wysyłamy. Reset demo usuwa decyzje wraz z docelowymi nazwami. Wcześniejsze decyzje nie są modyfikowane przez migrację. Walidacja tytułu w demo nie zastępuje walidacji MediaWiki.

## Granice i przyszłe rzeczywiste operacje

Nie uruchamiamy kodu oryginalnego gadżetu, nie wykonujemy żadnych zapisów na Wikipedii. W szczególności nie sprawdzamy rzeczywistej zajętości brudnopisu, nie przenosimy strony, nie usuwamy kategorii, szablonów EK/DNU, nie znakujemy przekierowania i nie wysyłamy wiadomości. W demo jedynie symulujemy decyzję oraz pokazujemy plan czynności. Rzeczywista implementacja musi rozpoznać pierwszego autora (w tym konta tymczasowe, ukryte i przypadki brudnopisu gościnnego), sprawdzić DNU i zasady, aktualną wersję, uprawnienie move oraz ewentualne suppressredirect, docelową stronę, poprawne powiadomienie i tag. Każdy krok wymaga osobnego potwierdzenia wyniku API i bezpiecznego obsłużenia częściowego sukcesu, bez powtarzania już udanych działań. Nie włączać zapisu przed testami OAuth i akceptacją planu operacji.
