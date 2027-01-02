"""Self-written adverts in Dutch, German, French and English, with the facts they should give."""
import time
import unittest

import facts
from sources.base import make_listing


def ad(title, description="", price=59000, **kw):
    return facts.enrich(make_listing("test", "1", "https://example.org/1", title, price, description=description, **kw))


# (title, description, extra raw fields, expected facts)
TYPE = [
    ("Hymer Free 540 hefdak 2022", "", {}, dict(camper_type="bus", converter="Hymer", model="Free 540", name="Hymer Free 540", roof="hefdak")),
    ("Hymer Free S 600 Mercedes 4x4", "", {}, dict(camper_type="bus", base="Mercedes", model="Free S 600", length_cm=593, length_est=1)),
    ("Hymer Grand Canyon S 4x4 Aufstelldach", "", {}, dict(camper_type="bus", model="Grand Canyon S", length_cm=None, roof="hefdak")),
    ("Hymer Exsis-t 474 2021", "Mooie halfintegraal camper", {}, dict(camper_type="other", converter="Hymer")),
    ("Hymer B-Klasse MC T 580", "", {}, dict(camper_type="other")),
    ("Hymer Tramp S 685", "", {}, dict(camper_type="other")),
    ("Hymer 2021 automaat", "Nette camper, accident free, 2 winterbanden.", {}, dict(camper_type="unknown", converter="Hymer")),
    ("Hymer 2021 automaat", "Prachtige buscamper op Fiat Ducato.", {}, dict(camper_type="bus", base="Fiat", converter="Hymer")),
    ("Knaus Boxstar 600 Street", "", {}, dict(camper_type="bus", converter="Knaus", model="Boxstar 600", length_cm=599, length_est=1)),
    ("Knaus Boxdrive 680 ME", "", dict(make="MAN"), dict(camper_type="bus", base="MAN", converter="Knaus", length_cm=684)),
    ("Knaus Van TI Plus 650 MEG", "", {}, dict(camper_type="other")),
    ("Knaus Sky TI 700 MEG Platinum", "", {}, dict(camper_type="other")),
    ("Weinsberg CaraTour 540 MQ", "", {}, dict(camper_type="bus", converter="Weinsberg", model="CaraTour 540", length_cm=541, length_est=1)),
    ("Carabus 630 ME Fire Edition", "", {}, dict(camper_type="bus", converter="Weinsberg", length_cm=636)),
    ("Weinsberg CaraCompact 600 MEG Edition Pepper", "", {}, dict(camper_type="other", length_cm=None)),
    ("Adria Twin Supreme 640 SLB", "", {}, dict(camper_type="bus", converter="Adria", length_cm=636)),
    ("Adria Matrix Plus 670 SL", "", {}, dict(camper_type="other")),
    ("Poessl Roadcruiser Citroen Jumper", "", {}, dict(camper_type="bus", converter="Pössl", base="Citroën", brands=["Citroën", "Pössl"])),
    ("Possl 2Win Plus 163 PS", "", {}, dict(camper_type="bus", converter="Pössl", model="2Win Plus", length_cm=599, length_est=1)),
    ("Roadcar R540 Ducato", "", {}, dict(camper_type="bus", converter="Roadcar", base="Fiat", length_cm=541, name="Roadcar R540")),
    ("Globecar Summit 600", "", {}, dict(camper_type="bus", converter="Globecar", length_cm=599)),
    ("Clever Tour 540", "", {}, dict(camper_type="bus", converter="Clever")),
    ("Clever ingedeelde buscamper Fiat Ducato", "", {}, dict(camper_type="bus", converter="", base="Fiat")),
    ("Buerstner Lineo C 540", "", {}, dict(camper_type="bus", converter="Bürstner", model="Lineo C 540", length_cm=541)),
    ("Bürstner Lyseo TD 690 G", "", {}, dict(camper_type="other")),
    ("Dethleffs Globetrail 600 DR", "", {}, dict(camper_type="bus", converter="Dethleffs")),
    ("Dethleffs Trend T 6717", "", {}, dict(camper_type="other")),
    ("Sunlight Cliff 540 Adventure Edition", "", {}, dict(camper_type="bus", converter="Sunlight", length_cm=541)),
    ("Sunlight T 68 2022", "", {}, dict(camper_type="other")),
    ("Carado CV 600", "", {}, dict(camper_type="bus", converter="Carado", length_cm=599)),
    ("Carado T 338", "", {}, dict(camper_type="other")),
    ("Malibu Van Charming 600 DB", "", {}, dict(camper_type="bus", converter="Malibu")),
    ("Chausson V594 Max First Line", "", {}, dict(camper_type="bus", converter="Chausson", model="V594", length_cm=599)),
    ("Chausson 640 Titanium", "", {}, dict(camper_type="other")),
    ("Hobby Vantana K60 FT", "", {}, dict(camper_type="bus", converter="Hobby", length_cm=599)),
    ("Hobby Beachy 420", "", {}, dict(camper_type="other")),
    ("Dreamer D55 Fun", "", {}, dict(camper_type="bus", converter="Dreamer")),
    ("Laika Kosmo 209 L", "", {}, dict(camper_type="other")),
    ("Laika Kosmo Camper Van 6.0", "", {}, dict(camper_type="bus")),
    ("Roller Team Livingstone 5 Sport", "", {}, dict(camper_type="bus", converter="Roller Team")),
    ("Benimar Benivan 120", "", {}, dict(camper_type="bus", converter="Benimar")),
    ("VW California Ocean T6.1 DSG", "", dict(year=2021), dict(camper_type="bus", base="Volkswagen", model="California Ocean", gear="automaat", length_cm=490, length_est=1)),
    ("Volkswagen California Ocean", "", dict(year=2024), dict(camper_type="bus", length_cm=None)),
    ("Volkswagen Grand California 600", "", {}, dict(camper_type="bus", length_cm=599, name="Volkswagen Grand California 600")),
    ("Mercedes-Benz V 250 d Marco Polo", "", dict(make="Mercedes-Benz"), dict(camper_type="bus", base="Mercedes", model="Marco Polo", brands=["Mercedes"])),
    ("Ford Transit Custom Nugget Plus 130 PS", "", dict(year=2021), dict(camper_type="bus", base="Ford", model="Nugget Plus", length_cm=534)),
    ("Ford Nugget", "", dict(year=2021), dict(camper_type="bus", length_cm=None)),
    ("Renault Trafic camper L2H1", "", {}, dict(camper_type="bus", base="Renault", roof="standaard")),
    ("Toyota Proace", "Omgebouwd tot camper met bed, keukenblok en koelkast.", {}, dict(camper_type="bus", base="Toyota")),
    ("Fourgon aménagé Peugeot Boxer", "", {}, dict(camper_type="bus", base="Peugeot")),
    ("Fiat Ducato Kastenwagen L2H2 Klima", "Gepflegter Transporter, 3 Sitzplätze, AHK.", {}, dict(camper_type="other", base="Fiat", seats=3)),
    ("Mercedes Sprinter L2H2", "Ideaal om een camper van te maken.", {}, dict(camper_type="other")),
    ("VW Crafter, geeignet als Wohnmobil-Ausbau", "Leerer Kastenwagen.", {}, dict(camper_type="other")),
    ("Volkswagen Multivan 2.0 TDI", "Dealer voor campers en bestelwagens.", {}, dict(camper_type="other", fuel="diesel")),
    ("Camper van 2021 te koop", "Mooie camper van particulier.", {}, dict(camper_type="unknown")),
    ("Fiat Ducato camper", "Ruime alkoof met 6 slaapplaatsen", {}, dict(camper_type="other")),
    ("Buscamper Ducato, geen halfintegraal", "", {}, dict(camper_type="bus")),
    ("Wohnwagen Fendt Bianco 465", "", {}, dict(camper_type="other")),
    ("Buscamper te huur, Hymer Free 600", "", dict(price=120), dict(camper_type="other")),
    ("Hymer Free 600 ex-verhuur te koop", "", {}, dict(camper_type="bus")),
    ("Pössl Summit 540", "Vermietung ab 95 € pro Tag, Mindestmiete 3 Tage", dict(price=95), dict(camper_type="other")),
    ("Gezocht: buscamper Pössl of Hymer", "", dict(price=None), dict(camper_type="other")),
    ("Suche Kastenwagen Wohnmobil bis 50.000", "", {}, dict(camper_type="other")),
    ("Pössl Summit 540, neuer Besitzer gesucht", "", {}, dict(camper_type="bus")),
    ("Busvorzelt für VW California", "", dict(price=350), dict(camper_type="other")),
    ("Matras voor Hymer Free 540", "", dict(price=200), dict(camper_type="other")),
    ("Hefdak, zonnepaneel en luifel: Pössl Summit 540", "", dict(mileage=42000), dict(camper_type="bus", roof="hefdak", solar=1)),
    ("VW California Modellauto 1:18", "", dict(price=60), dict(camper_type="other")),
    ("Hobby OnTour Van 600 FT Markise", "", dict(make="HOBBY"), dict(camper_type="bus", converter="Hobby")),
    ("Bürstner Playa Limited C 530", "", {}, dict(camper_type="bus", converter="Bürstner")),
    ("Giottivan Rapido 60T 9379 km", "", {}, dict(camper_type="bus", converter="Giottiline")),
    ("Volkswagen Caddy California Maxi", "", dict(year=2022), dict(camper_type="bus", model="Caddy", length_cm=None)),
    ("VW T7 California Beach", "", dict(year=2025), dict(camper_type="bus", length_cm=517, length_est=1)),
    ("Volkswagen Transporter T6.1 L2H1 camper", "", dict(year=2021), dict(camper_type="bus", length_cm=530, roof="standaard")),
    ("Ford Nugget 320 L2 Aufstelldach", "", dict(year=2025), dict(camper_type="bus", length_cm=545)),
    ("Pössl 2 Win R Plus", "", {}, dict(name="Pössl 2Win", length_cm=599)),
    ("Weinsberg CaraBus Grey Edition Fire 540 MQ", "", {}, dict(name="Weinsberg CaraBus 540", length_cm=541)),
    ("Mercedes-Benz Marco Polo", "Tausch möglich. Pössl und Hymer ab Lager.", dict(make="Mercedes-Benz"), dict(converter="", brands=["Mercedes"])),
    ("Pilote Atlas Trail A 603 G", "", dict(body="Kastenwagen"), dict(camper_type="bus", length_cm=598)),
    ("Fiat Bavaria campervan te koop", "", dict(make="Bavaria"), dict(camper_type="bus", base="Fiat", converter="Bavaria")),
    ("Bavaria T 696", "", {}, dict(camper_type="other")),
    ("Regalsystem für Kastenwagen", "Regale in vielen Größen", dict(price=450, body="Kastenwagen"), dict(camper_type="other")),
    ("Schwerlastauszug für Sprinter", "", dict(price=600, body="Kastenwagen"), dict(camper_type="other")),
    ("Campers aangeboden", "Partij campers, wisselend aanbod.", dict(price=None, body="Buscamper"), dict(camper_type="other")),
    ("Pössl Summit 600", "Partij is btw verlegd", dict(year=2022, body="Buscamper"), dict(camper_type="bus")),
    ("Knaus/Weinsberg 640 automaat", "", dict(make="Pössl", body="Buscamper"), dict(camper_type="bus", converter="Knaus", brands=["Knaus"])),
    ("Giottivan Rapido 60T", "", dict(make="Rapido", body="Buscamper"), dict(converter="Giottiline", length_cm=599)),
    ("VAN-Jorn modulaire buscamper Peugeot Boxer L3H2", "", {}, dict(camper_type="bus", converter="VAN-Jorn", base="Peugeot", length_cm=600)),
    ("Mega Mobil Revolution 640", "", {}, dict(camper_type="bus", converter="Mega Mobil", length_cm=636)),
    ("Robeta Adonis W907", "", {}, dict(base="Mercedes", converter="Robeta")),
    # lengths from docs/model-lengths.json
    ("Chausson V594 S", "", {}, dict(length_cm=541)),
    ("Challenger V114S Road Edition", "", {}, dict(length_cm=541)),
    ("Challenger V114 Max", "", {}, dict(length_cm=599)),
    ("Pössl Vario 545", "", {}, dict(length_cm=541, length_est=1)),
    ("Bürstner Eliseo C 543", "", {}, dict(length_cm=541)),
    ("Weinsberg CaraTour 550 MQ Ford Transit", "", {}, dict(length_cm=553)),
    ("Bürstner Lineo C 550", "", {}, dict(length_cm=553)),
    ("Ahorn Camp Van 550", "", {}, dict(length_cm=558)),
    ("Mobilvetta Admiral K 5.1", "", {}, dict(length_cm=599)),
    ("McLouis Menfys 4 Prestige", "", {}, dict(length_cm=636)),
    ("Rapido Dreamer Select D68", "", {}, dict(length_cm=636)),
    ("Malibu Charming GT640", "", {}, dict(length_cm=636)),
    ("Hymer Yellowstone", "", {}, dict(camper_type="bus", length_cm=None)),
    ("Hymer Grand Canyon", "", {}, dict(camper_type="bus", length_cm=None)),
    ("Bürstner Copa C 500", "", {}, dict(length_cm=None)),
    ("Bürstner Copa 600 Holiday", "", {}, dict(length_cm=None)),
    ("Renault Trafic camper L1", "", dict(year=2022), dict(length_cm=None)),
    ("VW California 6.1 Ocean", "", dict(year=2023), dict(length_cm=490)),
    ("VW California Ocean 2018", "", {}, dict(length_cm=490)),
    ("Volkswagen Transporter T6.1 camper L1H1", "", dict(year=2020), dict(length_cm=490)),
    # the site's own category
    ("Volkswagen Transporter", "", dict(make="Volkswagen", body="Camper"), dict(camper_type="bus")),
    ("Fiat Ducato", "", dict(make="Fiat", body="Camper"), dict(camper_type="unknown")),
    ("Hymer Etrusco", "", dict(make="Hymer", model="Etrusco", version="CV640 SB Automaat", body="Camper"),
     dict(camper_type="bus", converter="Etrusco", length_cm=636, brands=["Etrusco", "Hymer"])),
    ("Hymer Eriba", "", dict(make="Hymer", model="Eriba", version="B680MC Automaat", body="Camper"), dict(camper_type="other")),
    ("Bürstner B66 C 600", "", dict(body="busmodel"), dict(camper_type="bus")),
    ("Mooie camper 2021", "", dict(body="Buscamper"), dict(camper_type="bus")),
    ("Dethleffs 2021", "", dict(body="Camper: Panel van"), dict(camper_type="bus")),
    ("Fiat Ducato camper", "", dict(body="Teilintegrierter"), dict(camper_type="other")),
    ("Hymer Exsis-i 474", "", dict(body="Kastenwagen"), dict(camper_type="other")),
]

BRAND = [
    ("Fiat Ducato buscamper 2021", "Zoekwoorden: Hymer, Pössl, Knaus, Westfalia, hefdak, toilet, solar", {}, dict(converter="", brands=["Fiat"], roof="", toilet=None, solar=None)),
    ("Kastenwagen Wohnmobil 2022", "Wir sind Händler für Hymer, Bürstner und Carado.", {}, dict(converter="")),
    ("Ford Transit camper", "Met Westfalia trekhaak en Thule luifel", {}, dict(converter="", base="Ford")),
    ("Camper 2020", "Pössl Summit 600 auf Citroën Jumper, Kastenwagen.", {}, dict(converter="Pössl", base="Citroën")),
    ("Pössl Summit 540", "Inruil van uw Hymer of Knaus mogelijk. Lichtgewicht, dreamer fans opgelet.", {}, dict(converter="Pössl")),
    ("Camper Van Free 600 Campus", "", dict(make="Hymer", model="Free"), dict(converter="Hymer", camper_type="bus")),
    ("Summit 540 Plus", "", dict(make="Pössl", model="Summit"), dict(converter="Pössl", name="Pössl Summit 540", length_cm=541)),
    ("Camper", "", dict(make="Andere"), dict(brands=[])),
    ("Twin bedden, free parking, clever idee: buscamper", "", {}, dict(converter="")),
    ("VW T6.1 Camper", "", dict(make="VW"), dict(base="Volkswagen", brands=["Volkswagen"])),
]

BASE = [
    ("Merk motor: Fiat", "Fiat"), ("Onderstel: Fiat", "Fiat"), ("Chassis: Ford", "Ford"), ("Automerk camper: Renault", "Renault"), ("Citroen 2.2 BlueHDI 140 pk", "Citroën"),
    ("2.184 cc Fiat Multijet motor", "Fiat"), ("auf Basis des Citroën Jumper", "Citroën"), ("Wir verkaufen unseren Camper auf Citroën Jumper", "Citroën"),
    ("Chassis en motor: zeer goed", ""),
]

LENGTH = [
    ("Lengte : 6m36\nBreedte : 2m05\nHoogte : 2m65", 636), ("Breedte: 208 cmOpbouwlengte: 636 cmStahoogte: 195 cm", 636),
    ("Lengte 5,41 m", 541), ("Länge: 541 cm", 541), ("Gesamtlänge 5413 mm", 541), ("Länge: 5.413 mm", 541), ("Länge: 541", 541),
    ("L x B x H: 5413 x 2050 x 2524 mm", 541), ("Afmetingen 5,41 x 2,05 x 2,58 m", 541), ("Länge/Breite/Höhe: 599/205/265 cm", 599),
    ("Breedte 205 cm, lengte 541 cm, hoogte 258 cm", 541), ("De bus is 5,41 meter lang.", 541), ("Slechts 5.41m dus past overal", 541),
    ("Longueur: 5m41", 541), ("Length 5.99 m", 599), ("Bed 196 x 140 cm", None), ("Lengtebed 1,96 m lang", None), ("Markise 4,50 m", None),
    ("Luifel lengte 4,00 m", None), ("Radstand 4035 mm", None), ("Bettlänge 196 cm, Radstand: 4.035 mm", None), ("Wendekreis 12,5 m", None),
    ("Unter 6 m Länge", None), ("Höhe 2,58 m, Breite 2,05 m", None), ("Länge 5,41 m, Bett 1,90 m, Markise 4,00 m", 541),
    ("Verfügbar: Länge 5,41 m oder Länge 5,99 m", None), ("Kilometerstand 54.100", None), ("Länge (mm): 5998", 600),
]

ROOF = [
    ("Optional ex-factory: sleeping roof €6,780", ""), ("Optioneel af-fabriek verkrijgbaar:\nSlaapdak in lakkleur € 6.780,00\nPrijs incl. btw", ""),
    ("Wij kunnen deze bus nog verder voorzien van:\ndakramen, slaaphefdak, zonnepanelen", ""), ("Optional mit Aufstelldach, PV, 18 Zoll Felgen", ""),
    ("Deze bus kan 4 personen vervoeren en is voorzien van: hefdak", "hefdak"), ("sleeping roof", "hefdak"),
    ("met slaaphefdak", "hefdak"), ("mit Aufstelldach", "hefdak"), ("Schlafdach in Schwarz", "hefdak"), ("toit relevable", "hefdak"), ("pop-up roof", "hefdak"),
    ("pop top", "hefdak"), ("Hubdach vorne", "hefdak"), ("geen hefdak", ""), ("ohne Aufstelldach", ""), ("hefdak mogelijk", ""), ("Aufstelldach gegen Aufpreis", ""),
    ("Hefdak: nee", ""), ("hefdak voor € 6.500 extra", ""), ("Optional gegen Aufpreis:\n- Aufstelldach\n- Solaranlage\n", ""), ("Hochdach", "hoogdak"),
    ("L2H2 uitvoering", "hoogdak"), ("Hochdach mit Aufstelldach", "hoogdak_hefdak"), ("zonder hefdak, wel hoogdak", "hoogdak"), ("L2H1", "standaard"),
    ("H7 verlichting", ""), ("wij kunnen een hefdak inbouwen", ""), ("Kein Schlafdach, Normaldach", "standaard"),
]

EQUIPMENT = [
    ("Wordt aangeboden exclusief luifel en zonnepanelen.", dict(solar=None)), ("excl. zonnepaneel", dict(solar=None)), ("Prijs excl. btw, met zonnepaneel", dict(solar=1)),
    ("Kabelvoorbereiding voor zonnepaneel- en satellietinstallatie", dict(solar=None)), ("LiFePO4, PV, Wechselrichter", dict(solar=1)),
    ("Wij kunnen hem voorzien van: luifel, zonnepanelen", dict(solar=None)), ("Luifel antracietZonnepaneelTruma Combi", dict(solar=1, heating=1)),
    ("Ringverwarming", dict(heating=1)), ("VerwarmingCirculatie-verwarmingExterieur", dict(heating=1)), ("Stoel verwarming", dict(heating=None)),
    ("KlimaAutomatik", dict(gear="")), ("Ruimtedouche", dict(shower=1)),
    ("Bad & Toilette\nAktuell ist keine Toilette verbaut. Alle Anschlüsse für gängige Trenntoiletten sind vorbereitet.", dict(toilet=0)),
    ("Sitze mit Gurt: 4", dict(seats=4)), ("Zitplaatsen met gordel: 4", dict(seats=4)), ("4 gehomologeerde zitplaatsen", dict(seats=4)), ("3-Sitze", dict(seats=3)),
    ("4 Slaapplekken", dict(beds=4)), ("Slaaphefdak 4-Pers!!", dict(beds=4)), ("bus voor 4 personen", dict(beds=None)), ("Dwarsbed 2 persoons, hefdak", dict(beds=None)),
    ("103 kw -9 speed automaat euro 6d", dict(gear="automaat", solar=None)), ("Zonnepaneel euro 6", dict(solar=1)),
    ("Toilet en douche aanwezig", dict(toilet=1, shower=1)), ("zonder toilet", dict(toilet=0)), ("ohne Dusche und WC", dict(toilet=0, shower=0)),
    ("zonder toilet, douche of keuken", dict(toilet=0, shower=0)), ("Kein WC, aber Dusche", dict(toilet=0, shower=1)), ("WC: nein, Dusche: ja", dict(toilet=0, shower=1)),
    ("Thetford Kassettentoilette", dict(toilet=1)), ("Porta Potti", dict(toilet=1)), ("geen vast toilet, wel een porta potti", dict(toilet=1)),
    ("Buitendouche", dict(shower=None)), ("Außendusche im Heck", dict(shower=None)), ("Nasszelle mit Waschbecken", dict(toilet=1, shower=1)),
    ("Platz für Porta Potti", dict(toilet=None)), ("Ohne Mängel, mit WC", dict(toilet=1)),
    ("Standheizung Webasto", dict(heating=1)), ("Truma Combi 6", dict(heating=1)), ("dieselkachel", dict(heating=1, fuel="")), ("standkachel", dict(heating=1)),
    ("Sitzheizung und Frontscheibenheizung", dict(heating=None)), ("stoelverwarming, airco Truma Aventa", dict(heating=None)), ("ohne Standheizung", dict(heating=0)),
    ("Vorbereitung Standheizung", dict(heating=None)), ("Heizung", dict(heating=1)),
    ("Solaranlage 120 W", dict(solar=1)), ("zonnepaneel 200Wp", dict(solar=1)), ("Vorbereitung Solar", dict(solar=None)), ("Solarvorbereitung", dict(solar=None)),
    ("voorbereid voor zonnepanelen", dict(solar=None)), ("panneau solaire", dict(solar=1)), ("geen zonnepaneel", dict(solar=0)), ("Solar nachrüstbar", dict(solar=None)),
    ("4 slaapplaatsen, 4 zitplaatsen", dict(beds=4, seats=4)), ("2+2 Schlafplätze", dict(beds=4)), ("Schlafplätze: 2, Sitzplätze: 4", dict(beds=2, seats=4)),
    ("4 zit- en slaapplaatsen", dict(beds=4, seats=4)), ("twee slaapplaatsen", dict(beds=2)), ("2 Schlafplätze im Heck", dict(beds=None)), ("2 Sitze beheizt", dict(seats=None)),
    ("Automatikgetriebe", dict(gear="automaat")), ("9-traps automaat", dict(gear="automaat")), ("Klimaautomatik, Start-Stopp-Automatik", dict(gear="")),
    ("automatische airco, handgeschakeld", dict(gear="handgeschakeld")), ("Schaltgetriebe", dict(gear="handgeschakeld")), ("6-Gang-Schaltgetriebe", dict(gear="handgeschakeld")),
    ("2.3 Multijet 140 pk", dict(fuel="diesel")), ("Standheizung Diesel", dict(fuel="")), ("2.0 TSI benzine", dict(fuel="benzine")), ("Plug-in hybrid", dict(fuel="hybride")),
]


class Facts(unittest.TestCase):
    maxDiff = None

    def expect(self, got, want, text):
        for key, value in want.items():
            self.assertEqual(got[key], value, f"{key}: {text!r}")

    def test_type_brand_model(self):
        for title, description, extra, want in TYPE + BRAND:
            with self.subTest(title):
                self.expect(ad(title, description, **extra), want, title)

    def test_base_from_text(self):
        for text, want in BASE:
            with self.subTest(text):
                self.expect(ad("Hymer Free 540", text), dict(base=want), text)
        self.expect(ad("VR Van H3", "Basis: Citroën Jumper", make="Fiat", body="Kastenwagen"), dict(base="Citroën", brands=["Citroën"]), "label beats make")
        self.expect(ad("Weinsberg CaraTour 600 MQ Ford Autom. AHK"), dict(gear="automaat", base="Ford", length_cm=598), "Autom.")
        self.expect(ad("Hymer Free 540 autom. Trittstufe"), dict(gear=""), "step")

    def test_wrongly_ticked_site_fields(self):
        self.expect(ad("Buscamper", "Stoel verwarming\nBuiten douche aansluiting", heating=1, shower=1), dict(heating=None, shower=None), "lookalikes")
        self.expect(ad("Buscamper", "Stoelverwarming, Truma kachel, buitendouche", heating=1, shower=1), dict(heating=1, shower=1), "real")
        self.expect(ad("Buscamper", "Keine Toilette verbaut, Anschlüsse vorbereitet", toilet=1), dict(toilet=0), "not built in")
        self.expect(ad("Buscamper", "Aantal slaapplaatsen: 3", beds=2), dict(beds=3), "beds are not berths")

    def test_length_table(self):
        self.assertTrue(all(path.is_file() for path in facts.DATA_FILES))
        self.assertEqual(facts._L_LENGTH["Ducato"][2], 541)

    def test_length_from_text(self):
        for text, want in LENGTH:
            with self.subTest(text):
                got = ad("Buscamper Fiat Ducato", text)
                self.expect(got, dict(length_cm=want, length_est=0), text)

    def test_length_order_of_trust(self):
        self.expect(ad("Weinsberg CaraTour 540", "Länge 5,45 m", length_cm=541), dict(length_cm=541, length_est=0), "site")
        self.expect(ad("Weinsberg CaraTour 540", "Länge 5,45 m"), dict(length_cm=545, length_est=0), "text")
        self.expect(ad("Weinsberg CaraTour 540", length_cm=205), dict(length_cm=541, length_est=1), "implausible site value")
        self.expect(ad("Fiat Ducato buscamper L2H2"), dict(length_cm=541, length_est=1, roof="hoogdak"), "L2H2")
        self.expect(ad("Fiat Ducato buscamper L2 of L3"), dict(length_cm=None, length_est=0), "two sizes")
        self.expect(ad("Hymer Free 5.40 m hefdak"), dict(length_cm=540, length_est=0), "title")
        self.expect(ad("Weinsberg CaraBus"), dict(length_cm=None), "several lengths")

    def test_roof(self):
        for text, want in ROOF:
            with self.subTest(text):
                self.expect(ad("Buscamper Fiat Ducato", text), dict(roof=want), text)
        self.expect(ad("Buscamper", "geen hefdak", roof="hefdak"), dict(roof="hefdak"), "site")

    def test_equipment(self):
        for text, want in EQUIPMENT:
            with self.subTest(text):
                self.expect(ad("Buscamper Fiat Ducato", text), want, text)

    def test_site_fields_win(self):
        got = ad("Buscamper", "zonder toilet, handgeschakeld, benzine, 4 slaapplaatsen", toilet=True, shower=False, beds="2", seats=4, gear="Automatik", fuel="Diesel")
        self.expect(got, dict(toilet=1, shower=0, beds=2, seats=4, gear="automaat", fuel="diesel"), "site")
        self.expect(ad("Buscamper", fuel="Elektro/Benzin"), dict(fuel="hybride"), "hybrid")

    def test_van_from_model(self):
        def van(title, text=""):
            x = facts.enrich(make_listing("x", 1, "https://example.test/1", title, 60000, description=text))
            return x["base"], x["base_maybe"]
        self.assertEqual(van("Hymer Yellowstone 540"), ("", ["Fiat"]))
        self.assertEqual(van("Hymer Yellowstone 540 Fiat Ducato"), ("Fiat", []))
        self.assertEqual(van("Pössl Summit 600", "Fahrwerk: Fiat")[0], "Fiat")
        self.assertEqual(van("Pössl Summit 600", "Aufbau auf MAN Basis")[0], "MAN")

        def likely(title, **kw):
            return facts.enrich(dict(make_listing("x", 1, "https://example.test/1", title, 60000, **kw)))["base_maybe"]
        self.assertGreater(len(likely("Pössl Summit 600", year=2025, power_hp=140)), 1)     # sold on several vans with this engine
        self.assertEqual(likely("Pössl Summit 600", year=2022, power_hp=160), ["Fiat"])
        self.assertEqual(likely("Pössl Summit 600", year=2022, power_hp=165, gear="manual"), ["Citroën"])
        self.assertEqual(likely("Hymer Grand Canyon S 600"), ["Mercedes"])
        self.assertEqual(van("Pössl Summit 600", "Het onderstel is van het merk Peugeot.")[0], "Peugeot")
        raw = dict(make_listing("x", 1, "https://example.test/1", "Pössl Summit 600", 60000), engine_make="other")
        self.assertNotIn("Fiat", facts.enrich(raw)["base_maybe"])
        raw = dict(make_listing("x", 1, "https://example.test/1", "Pössl Summit 600", 60000), chassis="Citroën")
        self.assertEqual(facts.enrich(raw)["base"], "Citroën")

    def test_ordinary_vans_in_the_camper_section(self):
        def kind(title, description="", **kw):
            return facts.enrich(make_listing("autoscout24", 1, "https://example.test/1", title, 30000, description=description,
                                                  **{"body": "Camper: Panel van", **kw}))["camper_type"]
        for title in ("Fiat Doblo", "Renault Kangoo Rapid Advance L1", "Volkswagen Transporter Kasten AHK"):
            self.assertEqual(kind(title), "other", title)
        for title in ("Peugeot Traveller", "Fiat Ducato", "Opel Combo Camping", "Pössl Kasten"):
            self.assertEqual(kind(title), "bus", title)
        self.assertEqual(kind("Renault Kangoo", beds=2), "bus")
        self.assertEqual(kind("Renault Kangoo", "Ausgebaut als Camper mit Bett"), "bus")
        self.assertEqual(kind("Renault Kangoo", body="Buscamper of Camperbus"), "bus")

    def test_silent_advert_stays_unknown(self):
        got = ad("Camper te koop")
        self.expect(got, dict(camper_type="unknown", base="", converter="", brands=[], model="", length_cm=None, length_est=0, roof="", toilet=None,
                              shower=None, heating=None, solar=None, beds=None, seats=None, gear="", fuel="", name="Camper te koop"), "silent")
        self.assertFalse(facts.is_buscamper(got))
        self.assertTrue(facts.is_buscamper(ad("Hymer Free 540")))
        self.assertFalse(facts.is_buscamper(facts.enrich({"title": None})))

    def test_whole_adverts(self):
        got = ad("Weinsberg CaraBus 540 MQ | Automatik | Solar | AHK",
                 "Fahrzeug: Fiat Ducato 2.2 Multijet 140 PS, 9-Gang Automatik\nLänge: 541 cm, Breite: 205 cm, Höhe: 258 cm\n"
                 "4 Sitzplätze, 2 Schlafplätze\nHeckbett 196 x 140 cm\nTruma Combi 4, Solaranlage 100 W, Markise 3,25 m\n"
                 "Bad mit Kassettentoilette und Dusche\nOhne Aufstelldach\nWir nehmen Ihr Fahrzeug in Zahlung: Hymer, Knaus, Teilintegrierte, Alkoven.")
        self.expect(got, dict(camper_type="bus", base="Fiat", converter="Weinsberg", brands=["Fiat", "Weinsberg"], length_cm=541, length_est=0, roof="",
                              toilet=1, shower=1, heating=1, solar=1, beds=2, seats=4, gear="automaat", fuel="diesel", name="Weinsberg CaraBus 540"), "de")
        got = ad("Volkswagen Transporter T6.1 L2 camper hefdak",
                 "Nette buscamper uit 2021 met 4 slaapplaatsen. Lengte 5,30 m. Webasto standkachel, zonnepaneel 175W.\nGeen toilet of douche.\nDSG automaat.")
        self.expect(got, dict(camper_type="bus", base="Volkswagen", length_cm=530, length_est=0, roof="hefdak", toilet=0, shower=0, heating=1, solar=1,
                              beds=4, gear="automaat"), "nl")

    def test_speed(self):
        text = "Mooie buscamper met bed 196 x 140 cm, geen schade, toilet en douche, Truma kachel, zonnepaneel, 4 zitplaatsen. " * 40
        start = time.perf_counter()
        for _ in range(20):
            ad("Hymer Free 540", text)
        for nasty in ("a" * 20000, "1" * 20000, " " * 20000, "geen " * 4000, "5,4 x " * 3000, "länge " * 3000, "-" * 20000, "ideaal voor " * 1600):
            ad("Buscamper", nasty)
        self.assertLess(time.perf_counter() - start, 10)


if __name__ == "__main__":
    unittest.main()
