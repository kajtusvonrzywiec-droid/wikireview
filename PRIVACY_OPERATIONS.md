# Prywatność 0.3.19 — czynności opiekuna i bramki wydania

## Funkcje
- /privacy: informacje, kontakt, czyszczenie lokalnych preferencji, eksport własnego konta serwerowego. Cookies i preferencje wymagają ostatecznej oceny PKE. Nie podawaj danych prywatnych w zgłoszeniach.
- Tabele z identyfikatorem konta są eksportowane wyłącznie z sesji (nie z UID w adresie). Stare rekordy zapisane pod nazwą wymagają dodatkowej weryfikacji; opcjonalny eksport operatora może obejmować potwierdzone historyczne nazwy i reakcje. Dane innych osób nie mogą być wydawane automatycznie.
- WR_PUBLIC_HELP_NOTES=1 dopiero po potwierdzeniu zasad Toolforge. Nowo wysłane teksty są wspólne; zapisane wcześniej pozostają prywatne, również po migracji. Wyłączona flaga nie cofa jawności już zapisanych wiadomości.
- Retencja zachowuje anonimowane struktury raportów i liczniki po 365 dniach od ostatniej aktywności zamkniętego problemu, usuwa notatki, nazwy, właścicieli i prośby. Zachowane identyfikatory wersji, rodzaje i daty mogą nadal pozwalać na wnioskowanie — to deidentyfikacja, nie gwarancja pełnej anonimowości. Dla aktywnych/osieroconych problemów potrzebna osobna weryfikacja. Nie zmieniamy historycznych wyników DNU/EK; teksty wpisane przez innych uczestników oraz tytuły/uzasadnienia wymagają indywidualnej oceny przy wnioskach.
- Retencja wygasłych cache DB i liczników antyspamowych (24 h po końcu rozliczanej godziny; ostrożnie 25 h od aktualnej chwili), co najwyżej 250 zamkniętych raportów w jednym przebiegu. Wbudowane TTL RAM są zachowane; fizyczne usunięcie nie zawsze odbywa się w chwili wygaśnięcia.
- **Automat retencji domyślnie w trybie podglądu**. Najpierw wykonaj backup, przetestuj na odrębnej bazie i zatwierdź zasady. Tylko WR_RETENTION_APPLY=1 (lub jawne --apply) uruchamia modyfikację. Nie ustawiaj flagi w lokalnych testach przypadkiem.

## Polecenia opiekuna
Lokalna fikcyjna baza: dodaj `--sqlite demo.sqlite3` przed podkomendą. Na Toolforge domyślnie używana jest skonfigurowana ToolsDB. W czynnościach indywidualnych najpierw zatrzymaj usługę i zadania zapisujące oraz zweryfikuj tożsamość wnioskodawcy, UID i właściciela każdej historycznej nazwy. Zwróć uwagę na ponownie użyte nazwy użytkowników. Nie wykonuj operacji opartych wyłącznie na niezweryfikowanej nazwie.
```
python privacy_wr.py retention
python privacy_wr.py retention --apply
python privacy_wr.py export-account --uid ID --name NAZWA --verified-name NAZWA --output /prywatny-katalog/dane.json
python privacy_wr.py remove-account --uid ID --verified-name NAZWA
python privacy_wr.py remove-account --uid ID --verified-name NAZWA --apply
python privacy_wr.py redact-text --event-id ID
python privacy_wr.py redact-text --event-id ID --apply
python privacy_wr.py redact-text --report-id ID --recipient UID --apply
```
Nazwy zawierające spacje w cudzysłowie. --verified-name można powtórzyć dla niezależnie zweryfikowanych aliasów. Nie wpisuj danych w publiczne logi. Usuń plik eksportu po bezpiecznym dostarczeniu. Usunięcie konta usuwa prywatne rekordy, prośby, powiązania i deidentyfikuje własne akcje, zachowując liczniki/strukturę zgłoszeń. Nie kasuje konta Wikimedia, danych wpisanych przez inne osoby ani treści publicznej Wikipedii. Wpisy historyczne, aliasy, kopie oraz operacje wymagające ponowienia po odtworzeniu wymagają kontroli człowieka. Nie ma samoobsługowego usuwania całego konta ani nieodwracalnego usuwania statystyk. Dla małego pilotażu przygotuj procedurę odpowiedzi zwykle w miesiąc, poufnego wydania i weryfikacji danych.

Na Toolforge po próbach można skonfigurować zadanie `privacy-maintenance` z Procfile raz dziennie (tak jak zadanie sync lub backup). Przed zmianą WR_RETENTION_APPLY porównaj dry-run z bazą. Nie uruchamiaj destrukcyjnych operacji równolegle z migracjami. Przed backupem i retencją na żywo sprawdź transakcje MariaDB, współbieżność i zgodność indeksów.

## Otwarte przed rzeczywistym pilotażem
1. Potwierdzenie WMCS/WMF Legal dotyczace centralnego UID oraz imiennej współpracy i ograniczonych pól tekstowych (§7.2). Nie wolno zbierać dodatkowych danych osobowych; ustalić moderację i sposób obsługi ukrytych wersji/komentarzy.
2. Formalna tożsamość administratora i role podmiotów, prawne podstawy przetwarzania i transferu do USA, odbiorcy, prawidłowa informacja PDO/RODO (art. 13/14, publiczni autorzy Wikipedii, prawa i skarga). Pseudonim i podany e-mail nie rozstrzygają formalnej tożsamości. Nie publikowano niezatwierdzonego imienia/nazwiska.
3. Wybór prywatnego magazynu offsite, transfer, zasady retencji infrastruktury i test odtworzenia MariaDB (BACKUP.md). Przywrócenie musi uwzględniać późniejsze wnioski o usunięcie; nie przywracać starej bazy do pracy bez weryfikacji.
4. Realne OAuth, testy dwóch lub więcej kont, reverse proxy, logi (w tym brak OAuth callback query string i danych formularzy), TLS, ograniczenia ToolsDB i test wydajności. Wersja nadal nie wykonuje żadnej edycji Wikipedii.
5. Publiczne repozytorium z licencją AGPL-3.0-or-later dla własnego kodu i CC-BY-SA-4.0 dla wydzielonych danych gadżetów. Zob. THIRD_PARTY_NOTICES.md; sprawdzić finalne zależności obrazu Toolforge. Bez sekretów i baz.
6. Plan incydentów, procedury dostępu i retencji, ocena obowiązku dokumentacji przetwarzania i DPIA, konfiguracja powiadomień. Po wdrożeniu technicznym zaktualizować zakładkę prywatności, wpisując rzeczywiste, a nie projektowane okresy. 
7. Dopiero po pilotażu rozważyć OAuth do rzeczywistych operacji edycyjnych, z kontrolą aktualnych rewizji, uprawnień, potwierdzeń, rejestru i obsługą częściowych błędów. W 0.3.19 uprawnienia edycyjne pozostają wyłączone.
