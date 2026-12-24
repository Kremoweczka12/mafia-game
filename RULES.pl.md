# Gra mafijna – zasady (v1)

English version: [RULES.md](RULES.md)

Turowa gra o terytorium dla wielu graczy. Nowy Jork, lata 30.

## Ustawienia

Wartości poniżej są domyślne. Tworząc pokój, gospodarz może zmienić: dochód
z każdego rejonu, cenę żołnierza, liczbę żołnierzy i kasę na start, karę za brak
rejonu oraz limit tur.

## Rodziny

Bonanno, Gambino, Genovese, Lucchese, Colombo.
Każda zaczyna z 30 żołnierzami i 0 $. Wolne rodziny mogą prowadzić boty.
Gospodarz (twórca pokoju) może grać albo być widzem.

| Rodzina | Kolor |
|---|---|
| Bonanno | czerwony |
| Gambino | niebieski |
| Genovese | zielony |
| Lucchese | żółty |
| Colombo | fioletowy |

## Wyjście z gry

Kto kliknie „Wyjdź”, oddaje rodzinę botowi na stałe. Kto straci połączenie
(zamknięta karta, brak zasięgu), po 60 sekundach jest zastępowany przez bota,
ale po powrocie przejmuje rodzinę z powrotem. Aby wrócić, wystarczy na tym samym
telefonie i w tej samej przeglądarce otworzyć ponownie link do gry. Gra otwarta
w drugiej karcie nie odbiera gracza karcie, która działa.

Kto odpadł, tylko obserwuje: nie może pomijać spóźnionych. Jeśli gospodarz
odpadł albo zniknął na dłużej niż 60 sekund, prowadzenie gry przejmuje ktoś,
kto jeszcze gra. Gdy poza obserwatorami nikogo już nie ma, tury stoją i na
rozłączonego gracza czekamy 5 minut.

W poczekalni rozłączony gracz znika po 2 minutach i zwalnia rodzinę (gdy nie ma
tam nikogo, pokój czeka 10 minut). Gospodarz może też wyrzucić dowolną osobę
przyciskiem „Wyrzuć”.

## Mapa

Schematyczna mapa Nowego Jorku z 5 rejonami. Każdy rejon ma podpis z nazwą
i dochodem oraz kolor rodziny, która go posiada (neutralny: szary).
Przy kolorze widać też nazwę właściciela.

## Rejony

| Rejon | Dochód na turę |
|---|---|
| Manhattan | 50 $ |
| Brooklyn | 45 $ |
| Queens | 40 $ |
| Bronx | 30 $ |
| Staten Island | 20 $ |

Na początku wszystkie rejony są neutralne.

## Tura

Wszyscy decydują jednocześnie i w tajemnicy:

- ilu żołnierzy zrekrutować (13 $ za jednego; rekrut działa w tej samej turze),
- ilu żołnierzy wysłać do których rejonów (można trzymać rezerwę).

Zakup zatwierdza się osobno: kasa od razu schodzi, a żołnierzy można od razu
rozmieścić. Zakupu nie da się cofnąć i obowiązuje także po upływie czasu.
Inni gracze widzą go dopiero po rozliczeniu tury.

Gospodarz przed startem ustawia czas na decyzję: bez limitu, 30 s, 1 min,
1,5 min, 2 min, 3 min (domyślnie), 4 min, 5 min lub 10 min. Kto nie zdąży zatwierdzić rozkazów, pasuje.

Rozliczenie po decyzjach wszystkich graczy (lub po upływie czasu):

1. Rekrutacja.
2. Walki.
3. Przejęcie rejonów.
4. Dochód z posiadanych rejonów.
5. Kara: rodzina bez żadnego rejonu traci 2 żołnierzy.
6. Eliminacja rodzin bez żołnierzy.

## Raport z tury

Po rozliczeniu wszyscy widzą raport. Nowa tura zaczyna się, gdy każdy żywy gracz
kliknie „Kontynuuj”. Gospodarz może nie czekać na spóźnionych. Przed startem
ustawia też czas na raport: bez limitu, 15 s, 30 s, 1 min, 1,5 min, 2 min (domyślnie),
3 min, 4 min, 5 min lub 10 min.
Po tym czasie raport zamyka się sam, a czas na rozkazy liczy się od nowa.

## Walka

- Walka następuje, gdy w rejonie są żołnierze co najmniej dwóch rodzin.
- Najsilniejsza rodzina wygrywa i traci tylu żołnierzy, ilu miała druga w kolejności. Pozostałe tracą wszystkich wysłanych.
  Przykład: A 20, B 10, C 5 → A zostaje 10, B 0, C 0.
- Remis najsilniejszych: wszyscy w rejonie giną, właściciel się nie zmienia.

## Własność rejonu

Rejon należy do rodziny i daje jej dochód, dopóki ktoś inny go nie przejmie
(wystarczy 1 żołnierz, jeśli nikt nie broni), także gdy nie ma w nim wojska.
Rejony wyeliminowanej rodziny stają się neutralne.

## Koniec gry

- Wygrywa ostatnia rodzina, która ma żołnierzy.
- Jeśli wszystkie pozostałe giną w tej samej turze, albo minie limit tur (domyślnie 10):
  więcej rejonów → więcej pieniędzy → więcej żołnierzy → remis.
