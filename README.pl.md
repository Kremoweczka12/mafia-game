# Gra mafijna

[English](README.md) · **Polski**

Zasady: [po polsku](RULES.pl.md), [in English](RULES.md)

Gra działa po polsku i po angielsku, patrz [Język](#język).

## Gotowy program na Windows

`MafiaGame.exe` to cała gra w jednym pliku. **Nie jest jeszcze zbudowany**;
instrukcja budowania jest niżej, a gotowy plik pojawi się w `dist/`. Graczowi nic
nie trzeba instalować: skopiuj plik, kliknij dwukrotnie i wybierz „Włącz grę”. Przy pierwszym
uruchomieniu Windows może ostrzec o nieznanym wydawcy: „Więcej informacji” →
„Uruchom mimo to”. Wyłączanie: „Wyłącz grę” albo zamknięcie okienka.

Po zmianach w grze plik trzeba zbudować na nowo (na Windows, w tym folderze):

```
python -m pip install -r requirements.txt pyinstaller
python build_exe.py
```

## Dla graczy ze źródeł (bez terminala)

Dołączający niczego nie instalują: otwierają adres od gospodarza w przeglądarce.

**Gospodarz na Windows:**

1. Raz zainstaluj [Pythona](https://www.python.org/downloads/) i na pierwszym
   ekranie zaznacz „Add python.exe to PATH”.
2. Kliknij dwukrotnie **MafiaGame.bat**. Otworzy się okienko.
3. Kliknij „Utwórz skrót na pulpicie”. Od teraz wystarczy ikona na pulpicie.
4. Wybierz, kto ma grać, i kliknij **Włącz grę**.

**Wyłączanie:** przycisk **Wyłącz grę** albo zamknięcie okienka. Samo zamknięcie
karty w przeglądarce nie wyłącza gry.

**macOS:** kliknij `MafiaGame.command` (Python z python.org).
**Linux:** uruchom raz `python3 gui.py`, potem użyj skrótu. Może być potrzebne
`sudo apt install python3-tk python3-venv`.

Po przeniesieniu folderu gry utwórz skrót ponownie.

## Uruchomienie z terminala

Potrzebny jest [Python](https://www.python.org/downloads/) 3.9 lub nowszy
(na Windows zaznacz przy instalacji „Add python.exe to PATH”) oraz internet
przy pierwszym uruchomieniu. Skopiuj cały folder gry (bez `.venv` i `.tools`).

| System | Polecenie |
|---|---|
| Windows | `start.bat` |
| Linux, macOS | `./start.sh` |

Skrypt sam instaluje biblioteki i uruchamia serwer pod http://localhost:8080.

| Opcja | Kto może grać |
|---|---|
| (brak) | tylko ten komputer |
| `--lan` | urządzenia w tej samej sieci (adres wypisze skrypt) |
| `--public` | każdy, kto dostanie adres (ngrok, a gdy się nie uda, Cloudflare) |
| `--public cloudflare` | to samo, ale tylko wybrany tunel (`cloudflare` albo `ngrok`) |
| `--port 9000` | inny port, gdy 8080 jest zajęty |
| `--lang en` | gra i komunikaty po angielsku (domyślnie `pl`) |

Przykład: `./start.sh --public` albo `start.bat --public --lang en`.

Telefony i tablety nie uruchamiają serwera, tylko dołączają przez przeglądarkę.

## Język

Gra jest po polsku albo po angielsku. Gospodarz wybiera język przy uruchomieniu:
`--lang en` albo `--lang pl` (domyślnie), a w okienku przełącznikiem
„Polski / English”. Każdy gracz może u siebie zmienić go przyciskami **PL / EN**
(strona tytułowa, zebranie rodzin, okno z pytaniem o imię) albo dopisując
`?lang=en` do adresu. Wybór zostaje na jego urządzeniu i ma pierwszeństwo przed
ustawieniem gospodarza.

Teksty gry są w `static/lang/pl.js` i `en.js`, a komunikaty konsoli i okienka
w `messages.py`.

## Jak grać

1. Gospodarz tworzy pokój (przy `--public` otwiera adres publiczny).
2. Pokazuje kod QR (przycisk „Pokaż kod QR”) albo klika „Kopiuj zaproszenie” i
   wysyła link. Po zeskanowaniu kodu wystarczy wpisać imię i „Dołącz”. Kod QR
   nie pojawi się, gdy grę otwarto pod `localhost` bez `--lan` i `--public`.
3. Każdy wybiera rodzinę. Gospodarz ustawia czasy i rozpoczyna grę.
   Wolne rodziny przejmują boty.

Gospodarz może wybrać „Tylko oglądam”: nie zajmuje rodziny. Jeśli grają same
boty, kolejne tury uruchamia przyciskiem „Następna tura” albo limit czasu.

## Uwagi o grze przez internet

- `--public` najpierw próbuje ngrok. Jeśli go nie ma albo nie odpowiada,
  przechodzi na Cloudflare; gdy nowy adres Cloudflare nie zaczyna działać
  w nieco ponad minutę, skrypt kończy z komunikatem.
- **ngrok** (zalecany): stały adres przy każdym uruchomieniu. Wymaga darmowego
  konta i jego tokena z
  [dashboard.ngrok.com](https://dashboard.ngrok.com/get-started/your-authtoken).
  Wklej token w polu „Token ngrok” w okienku (zapisze się w
  `~/.mafia-game-ngrok`) albo ustaw zmienną `NGROK_AUTHTOKEN` przed `start.py`.
  Z tokenem gra sama pobierze ngroka przy pierwszym użyciu (do `.tools/`, a dla
  `.exe` do `~/.mafia-game/`). Własny ngrok z `ngrok config add-authtoken ...`
  działa jak dotąd; pod WSL wystarczy ngrok zainstalowany w Windows. Darmowy plan ma limit
  [1 GB danych i 20 000 żądań na miesiąc](https://ngrok.com/docs/pricing-limits/free-plan-limits)
  (pierwsze wejście gracza to ok. 3 MB), a graczom pokazuje raz stronę z
  przyciskiem „Visit Site” i adresem IP komputera gospodarza. Po wyczerpaniu
  limitu użyj `--public cloudflare`.
- **Cloudflare** (zapas): bez konta i bez limitów, ale adres jest za każdym razem
  inny i bywa, że w ogóle nie zaczyna działać. Przy pierwszym użyciu skrypt
  pobiera `cloudflared` do folderu `.tools/`.
- Każdy, kto zna adres, może tworzyć pokoje. Po grze zamknij skrypt (Ctrl+C).
- Komputer gospodarza musi być włączony. Restart serwera kasuje trwające gry.
- Pod WSL opcja `--lan` wymaga dodatkowego przekierowania portu w Windows;
  prościej użyć `--public`.

## Podmiana zdjęć

Wystarczy wrzucić plik `.jpg`, `.png` lub `.webp` do `resources/` (portrety do
`resources/portraits/`) i odświeżyć
stronę. Liczy się nazwa pliku:

| Nazwa | Gdzie widać | Proporcje |
|---|---|---|
| `manhattan`, `brooklyn`, `queens`, `bronx`, `staten-island` | gazeta z tury | poziome |
| `portraits/bonanno`, `gambino`, `genovese`, `lucchese`, `colombo` | portret lidera przy wyborze rodziny | pionowe, ok. 3:4 |
| `title` (opcjonalne) | strona tytułowa; bez niego `brooklyn` | poziome |

Przy zmianie rozszerzenia usuń stary plik o tej samej nazwie. Zdjęcia są
automatycznie pokazywane w sepii. Imiona i opisy liderów: `dossiers` w
`static/lang/`.

## Testy

```bash
python3 -m unittest
```

## Pliki

| Plik | Zawartość |
|---|---|
| `game.py` | zasady gry |
| `bot.py` | losowy bot |
| `server.py` | pokoje i WebSocket |
| `start.py`, `start.sh`, `start.bat` | instalacja i uruchamianie |
| `gui.py`, `MafiaGame.bat`, `MafiaGame.command` | okienko bez terminala |
| `messages.py` | teksty konsoli i okienka (PL, EN) |
| `icon.ico`, `icon.png` | ikona skrótu |
| `resources/` | zdjęcia, patrz niżej |
| `static/index.html` | interfejs w przeglądarce |
| `static/lang/` | teksty gry i nagłówki prasowe (PL, EN) |
| `static/qr.js` | kod QR: [qrcode-generator](https://github.com/kazuhikoarase/qrcode-generator) 1.4.4 (MIT) |
| `static/fonts/` | czcionki gazetowe z Google Fonts (SIL OFL 1.1) |
| `static/map.js` | uproszczone granice dzielnic z [click_that_hood](https://github.com/codeforgermany/click_that_hood) |
| `test_game.py` | testy zasad |

## Licencja

[MIT](LICENSE). Zdjęcia w `resources/` są zastępcze i mogą mieć własne prawa autorskie; podmień je na własne (patrz „Podmiana zdjęć”).
