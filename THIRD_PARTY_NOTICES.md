# WikiReview PL — informacje o licencjach i autorstwie
Wersja 0.3.21 · 20 grudnia 2026 r.

## Licencja własnego kodu

Własny kod źródłowy WikiReview, jego testy i własna dokumentacja są udostępniane na warunkach GNU Affero General Public License, wersja 3 lub (według wyboru odbiorcy) dowolna późniejsza wersja opublikowana przez Free Software Foundation (`AGPL-3.0-or-later`). Zob. [LICENSE](LICENSE). Oznaczenia SPDX w plikach kodu odnoszą się do własnej implementacji.

Nie oznacza to zmiany licencji materiałów innych autorów. Wyodrębnione niżej dane gadżetów zachowują licencję CC BY-SA 4.0, a pobierane biblioteki i treści Wikipedii zachowują własne licencje.

## Dane pochodzące z gadżetów Wikipedii

Poniższe pliki nie są objęte AGPL-3.0-or-later. Są osobnymi, czytelnymi dla maszyny plikami danych udostępnianymi na warunkach [Creative Commons Uznanie autorstwa – Na tych samych warunkach 4.0 Międzynarodowe](https://creativecommons.org/licenses/by-sa/4.0/deed.pl) (`CC-BY-SA-4.0`, [tekst prawny](https://creativecommons.org/licenses/by-sa/4.0/legalcode)). Zachowano oznaczenia źródeł, autorów i zmian w samych plikach; należy je zachować przy dalszym udostępnianiu. Żadna licencja nie oznacza poparcia projektu przez autorów pierwotnych ani Wikimedia Foundation.

### Przenieś do brudnopisu (move-to-sandbox, 9.1)

- Dane: [third_party/move_to_sandbox_labels.json](third_party/move_to_sandbox_labels.json).
- Źródło: [MediaWiki:Gadget-move-to-sandbox.js, rewizja 79985880](https://pl.wikipedia.org/w/index.php?title=MediaWiki:Gadget-move-to-sandbox.js&oldid=79985880).
- Autorzy wskazani w kodzie: Beau, Wargo, Nux, Msz2001 i pozostali współtwórcy. [Pełna historia autorstwa](https://pl.wikipedia.org/w/index.php?title=MediaWiki:Gadget-move-to-sandbox.js&action=history).
- Zakres: dziesięć krótkich etykiet i ich kolejność z oryginału; dodano identyfikatory WikiReview i wyodrębniono dane do JSON. Własne, przeredagowane instrukcje, szablon wiadomości i logika formularza pozostają w kodzie WikiReview. Oryginalny skrypt OOUI/mw.Api nie jest dołączony, importowany ani uruchamiany przez aplikację.
- Licencja danych: CC-BY-SA-4.0. Informacja o pochodzeniu znajduje się także w zakładce „O WikiReview”.

### AjaxQuickDelete

- Dane: [third_party/ajax_quick_delete_ek_reasons.json](third_party/ajax_quick_delete_ek_reasons.json).
- Źródło: [MediaWiki:Gadget-AjaxQuickDelete.js, rewizja 80882541](https://pl.wikipedia.org/w/index.php?title=MediaWiki:Gadget-AjaxQuickDelete.js&oldid=80882541).
- Autorzy: Ilmari Karonen, DieBuche, Lupo, Rillke (w oryginale na Commons), Lampak, Msz2001 i pozostali współtwórcy; szybkie powody EK inspirowane forkiem Krzysiek 123456789. [Historia wersji polskiej](https://pl.wikipedia.org/w/index.php?title=MediaWiki:Gadget-AjaxQuickDelete.js&action=history) · [Historia oryginału na Commons](https://commons.wikimedia.org/w/index.php?title=MediaWiki:Gadget-AjaxQuickDelete.js&action=history).
- Zakres: dwadzieścia szybkich powodów EK, bez zmian treści i kolejności, wyodrębniono do JSON. Własna implementacja obsługi formularzy EK/DNU, walidacji, statystyk i symulacji nie dołącza, nie importuje ani nie uruchamia oryginalnego kodu gadżetu.
- Licencja danych: CC-BY-SA-4.0. Informacja o pochodzeniu znajduje się także w zakładce „O WikiReview”.

## Biblioteki i zależności

Repozytorium WikiReview zawiera własny kod, a nie kopie pakietów Pythona. Zależności są instalowane oddzielnie. Poniżej podano licencje ustalone w przeglądzie deklaracji wymagań, oficjalnych informacji projektów i dostępnych metadanych. Licencje pakietów i ich powiadomienia o autorstwie pozostają w mocy; przy dystrybucji ich kopii (np. obrazu kontenera) należy zachować wymagane informacje i spełnić warunki ich licencji.

| Pakiet | Zastosowanie | Licencja upstream | Źródło |
|---|---|---|---|
| Gunicorn (`>=23,<26`) | Serwer WSGI | MIT | [PyPI / projekt](https://pypi.org/project/gunicorn/) |
| PyMySQL (`>=1.1,<2`) | Klient MariaDB/ToolsDB | MIT | [PyPI](https://pypi.org/project/PyMySQL/) · [LICENSE](https://github.com/PyMySQL/PyMySQL/blob/main/LICENSE) |
| cryptography (`>=46,<51`) | Szyfrowanie kopii zapasowych | Apache-2.0 OR BSD-3-Clause | [PyPI](https://pypi.org/project/cryptography/) |
| certifi (opcjonalny, tryb lokalny) | Zestaw certyfikatów CA | MPL-2.0 | [PyPI](https://pypi.org/project/certifi/) |
| cffi (zależność pośrednia zależna od środowiska) | Interfejs kodu C | MIT-0 w sprawdzonej wersji 2.1.1; zweryfikować właściwą wersję | [PyPI](https://pypi.org/project/cffi/) |
| pycparser (zależność pośrednia) | Analiza kodu C | BSD-3-Clause | [PyPI](https://pypi.org/project/pycparser/) |
| packaging (zależność możliwa w obsługiwanych wydaniach Gunicorn) | Obsługa metadanych wersji | Apache-2.0 OR BSD-2-Clause | [PyPI](https://pypi.org/project/packaging/) |
| typing-extensions (warunkowo, m.in. dla starszych wersji Pythona) | Zgodność typowania | PSF-2.0 | [PyPI](https://pypi.org/project/typing-extensions/) |

Python, jego biblioteka standardowa, SQLite i systemowe komponenty środowiska wykonawczego nie są dołączone do archiwum kodu WikiReview. MariaDB/ToolsDB jest odrębną usługą; WikiReview korzysta z niej przez klienta. Treści i metadane pobierane z Wikipedii nie są własnym kodem WikiReview i zachowują właściwe warunki źródłowe. Własny kod nie zmienia tych licencji.

### Granice przeglądu

- Zakresy wersji w requirements.txt nie są pełnym zamrożonym wykazem zależności. Po zbudowaniu obrazu Toolforge należy wygenerować wykaz zainstalowanych pakietów (np. SBOM), sprawdzić licencje konkretnych wersji oraz ewentualnych komponentów natywnych w dystrybuowanych artefaktach (w tym bibliotek dołączonych do gotowych pakietów).
- W sprawdzonych licencjach pakietów nie stwierdzono konfliktu z udostępnieniem własnego kodu WikiReview na AGPL-3.0-or-later. Nie oznacza to objęcia tych pakietów licencją WikiReview.
- W przypadku przyszłego przejęcia oryginalnego kodu lub dalszej adaptacji materiałów gadżetów należy ponownie sprawdzić licencję, autorstwo i sposób połączenia. Nie zakłada się automatycznego przelicencjonowania CC BY-SA na AGPL.
- Ten plik dokumentuje pochodzenie i techniczną kontrolę licencji, nie stanowi formalnej opinii prawnej ani audytu gotowego obrazu produkcyjnego.
