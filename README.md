# Buscamper Tracker

Een persoonlijk overzicht van gebruikte buscampers in Nederland, Duitsland en België. De tracker bekijkt verkoopsites, zet de advertenties op één pagina en kan een melding naar je telefoon sturen als er een passende buscamper bij komt.

Je kunt hem op twee manieren gebruiken:

- **Online via GitHub**: werkt op je telefoon en computer, ook als je pc uit staat. Alleen hier werken meldingen.
- **Op je eigen Windows-pc**: werkt zolang het programma open is.

## Online instellen

1. **Maak de repository.** Log in op [GitHub](https://github.com/new), maak een **openbare** (public) repository met de naam `buscamper-tracker`. De code gaat er met git naartoe, in de branch `main`.
2. **Zet de website aan.** Open in de repository **Settings > Pages** en kies bij **Source**: **GitHub Actions**.
3. **Start de website en de eerste controle.** Ging het publiceren mis omdat Pages nog uit stond? Open dan het tabblad **Actions**, kies de mislukte taak en klik op **Re-run all jobs**. Kies daarna links **Advertenties verzamelen** en klik op **Run workflow**.
4. **Open de tracker** op `https://<jouw-gebruikersnaam>.github.io/buscamper-tracker/`. De advertenties verschijnen als de eerste controle klaar is.
5. **Maak een token**, zodat je vanaf de pagina iets kunt wijzigen. Open [een nieuw token](https://github.com/settings/personal-access-tokens/new) en kies:
   - **Repository access**: Only select repositories, en dan alleen `buscamper-tracker`
   - **Permissions**: **Contents** en **Actions**, allebei op **Read and write**
6. **Plak het token** in de tracker bij **Instellingen**. Het blijft in de browser op dat apparaat. Herhaal dit op elk apparaat waarop je wilt wijzigen. Op een iPhone heeft de app op je beginscherm een eigen opslag: vul het token daar apart in, ook als het al in Safari staat. Alleen kijken kan zonder token.

**Een token heeft een einddatum**, die je kiest als je het maakt. Daarna kun je nog wel kijken, maar niets meer bewaren. De pagina meldt dat het token is verlopen. Maak dan een nieuw token met dezelfde rechten, of vernieuw het oude via [je tokens op GitHub](https://github.com/settings/personal-access-tokens), en plak het opnieuw bij **Instellingen** op elk apparaat. Wil je alleen kijken, kies dan **Token verwijderen**; dan verdwijnt ook de melding. Het controleren van de sites en de meldingen gaan gewoon door.

Bij **Instellingen** kies je hoe vaak de sites worden bekeken. GitHub start geplande taken soms later of slaat ze over, dus een vast tijdstip is niet te garanderen. Op de pagina zie je wanneer de laatste controle was.

## Meldingen op je telefoon

Op een iPhone heb je iOS 16.4 of nieuwer nodig. Je kunt één telefoon tegelijk koppelen.

1. **Alleen iPhone:** open de tracker in Safari, tik op **Deel** en kies **Zet op beginscherm**. Zie je **Open als webapp**, zet dat dan aan. Open de tracker daarna vanaf je beginscherm.
2. Ga naar **Instellingen**, tik op **Meldingen aanzetten** en sta meldingen toe.
3. Tik op **Kopieer koppelcode** en open daarna **Geheimen op GitHub**. Laat de tracker open tot je klaar bent.
4. Kies **New repository secret**, vul als naam `WEB_PUSH` in, plak de code en bewaar. Bestaat `WEB_PUSH` al, vervang dan de inhoud.
5. Na de volgende controle krijg je een welkomstmelding. Sneller testen kan via **Actions > Meldingen versturen > Run workflow**.

**De koppelcode is privé.** Plak hem alleen in dat geheim, niet in een bestand, bericht of issue.

Zo werken de meldingen:

- Je krijgt een melding voor nieuwe advertenties die passen bij je bewaarde beginfilters.
- **Alles wat al in de tracker staat bij de welkomstmelding, telt als bekend.** De eerste controle geeft dus geen meldingen. Ook een site die nieuw is toegevoegd of voor het eerst werkt, geeft de eerste keer geen meldingen.
- Staat dezelfde bus op meerdere sites, dan krijg je meestal één melding. Soms herkent de tracker niet dat het dezelfde bus is.
- Bij meer dan drie nieuwe bussen krijg je één samenvatting.
- Sommige gegevens worden pas later gelezen. Gaat een advertentie daardoor, of door een lagere prijs, binnen een week alsnog passen, dan krijg je één keer een melding.
- Pas je de beginfilters aan, dan krijg je geen meldingen voor advertenties die al bekend waren.

Stoppen: kies **Uitzetten op dit apparaat** bij Instellingen en verwijder het geheim `WEB_PUSH` op GitHub.

## Op je eigen Windows-pc

1. Installeer [Python](https://www.python.org/downloads/) en vink tijdens de installatie **Add python.exe to PATH** aan.
2. Dubbelklik op `start.bat`.
3. Open `http://localhost:8643` als de pagina niet vanzelf opent.

Laat het venster open zolang je de tracker gebruikt. Sluit het om te stoppen.

## Filters

De tracker verzamelt alle merken vanaf bouwjaar 2020 tot € 100.000. Deze beginfilters staan aan als je de pagina voor het eerst opent. Je kunt je eigen keuze als beginfilters bewaren; die gelden ook voor de meldingen.

| Filter | Start |
|---|---|
| Bouwjaar | 2022 en nieuwer |
| Lengte | 5,30 tot 5,50 m |
| Kilometerstand | tot 75.000 km |
| Prijs | tot € 100.000 |
| Merk | Fiat |

Je kunt ook filteren op land, site, dak (zoals hefdak), versnellingsbak, slaapplaatsen, zitplaatsen, toilet, douche, verwarming en zonnepaneel. Merken zijn gegroepeerd per basisbus, de bus waarop de camper is gebouwd. Onder Fiat vallen dus ook Hymer, Malibu en Knaus op een Fiat. Klap een bus open om een campermerk te kiezen. Noemt een advertentie de bus niet, dan kijkt de tracker naar model, bouwjaar, motor en versnellingsbak. Past er maar één bus, dan staat er ‘waarschijnlijk’ bij. Passen er meer, zoals bij veel Pössls vanaf 2024, dan staat de camper apart onder ‘Basisbus onbekend’ en dus niet bij Fiat.

**Onbekend** betekent dat de advertentie iets niet vermeldt. Zo'n advertentie blijft zichtbaar, tenzij je onbekende gegevens verbergt. Het betekent dus niet dat iets ontbreekt: vraag het na bij de verkoper.

**≈** betekent dat de lengte is geschat op basis van het model. Controleer die altijd bij de verkoper.

## Sites

**De actuele lijst staat in de tracker zelf**, in het venster **Websites**.

| Land | Sites |
|---|---|
| Nederland | Marktplaats, Campers.nl, Gaspedaal, viaBOVAG.nl, Motorhome Depot, Campergallery, Poptop, De Jong |
| België | 2dehands, Dicar Motorhomes, Hainaut Caravaning, The Van Company, M-Motorhomes, DD Mobilhomes, Rijmaran, CTM Motorhomes, Depolim |
| Duitsland | Kleinanzeigen.de, Caravana.de, GAST Caravaning, Palmowski, Niese Caravan |
| Meerdere landen | AutoScout24, TruckScout24 (vooral Duitsland) |

De tracker volgt de robots.txt van elke site, leest rustig en omzeilt geen blokkades. Een site kan bezoeken weigeren of veranderen. De pagina toont per site of de laatste controle is gelukt.

**mobile.de** weigert automatische bezoeken en **caraworld.de** en **CampersCaravans.nl** staan dit alleen met toestemming toe. De tracker haalt daar niets op en geeft alleen een link naar de zoekpagina.

## Privacy

De repository is openbaar. Iedereen kan dus je bewaarde filters, favorieten, vastgezette advertenties en correcties lezen in de branch `data`. Zet daar geen persoonlijke gegevens in.

Je token en de koppelcode voor meldingen worden niet openbaar gemaakt. Het bestand `push-status.json` bevat alleen een willekeurig kenmerk, tijdstippen en gecodeerde nummers van advertenties van de laatste week.

## Voor ontwikkelaars

- `sources/`: één bestand per site. `docs/contract.md` beschrijft alle gegevensformaten.
- `collect.py` verzamelt de advertenties, `server.py` is de lokale versie en `static/` is de website.
- `static/filters.js` bevat de filterregels voor de website en de meldingen.
- `notifications/` verstuurt de meldingen na de workflow **Advertenties verzamelen**.

Tests, met Python 3.12 en Node 24:

```
pip install -r requirements.txt
python -m unittest discover -s tests
npm ci --prefix notifications --ignore-scripts
node --test tests/*.test.js tests/*.test.cjs
```
