"""Turns raw adverts (Dutch, German, French, English) into facts. Contract: docs/contract.md, sections 2 and 3.

Order of trust: fields stated by the site, then the advert text (title before description), then known model lengths.
Whatever the advert does not say stays None or "". All patterns run on folded text: lower case, no accents.
"""
import re
import unicodedata

import facts_lengths
import facts_models

DATA_FILES = (facts_lengths.FILE, *facts_models.FILES)     # a change here changes the facts too


def _fold(text):
    s = str(text or "").replace("ß", "ss").replace("²", " sq").replace("³", " cub").replace("×", "x")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = s.replace("\u2019", "'").replace("\u2013", "-").replace("\u2014", "-").replace("\r", "\n")
    return re.sub(r"[^\S\n]+", " ", s).replace("excl. ", "exclusief ")


# Some sites lose the line breaks: '208 cmOpbouwlengte: 636 cm', 'antracietZonnepaneelTruma'. Real CamelCase names stay whole.
_GLUED = re.compile(r"(?<=[a-zé\d)])" + "".join(f"(?<!{w})" for w in (
    "Cara Box Van Pop Eco Blue Space Multi Flow Road Globe Camp Cross Travel Klima Licht Start Stop Stopp Mc Giotti Easy Solar Hymer Free Summit Roller").split())
    + r"(?=[A-Z][a-z]{2})")


def _unglue(text):
    return _GLUED.sub("\n", str(text or ""))


def _rx(pattern):
    return re.compile(pattern)


# ---------------------------------------------------------------- brands and model lines

class _Converter:
    """kind: 'bus' = builds only panel vans, 'both' = the model decides, 'other' = no panel vans.
    Lines are 'Label' or 'Label=regex'. A label starting with '*' also identifies the brand without its name."""

    def __init__(self, name, brand, kind="both", bus="", other="", strict=False):
        self.name, self.kind, self.strict = name, kind, strict
        self.brand = _rx(rf"\b(?:{brand})(?![a-z])")
        self.alias = _rx(rf"(?:{brand})\b")
        self.bus = [self._line(x) for x in bus.split(";") if x]
        self.other = [self._line(x) for x in other.split(";") if x]
        self.solo = [x for x in self.bus + self.other if x[2]]

    @staticmethod
    def _line(text):
        solo = text.startswith("*")
        label, _, pattern = text.lstrip("*").partition("=")
        pattern = pattern or re.sub(r"[ -]", r"[ -]?", _fold(re.sub(r"^Cara(?=[A-Z])", "Cara ", label)))
        return label, _rx(rf"\b(?:{pattern})(?![a-z])"), solo


_VANWORD = r"(?:ducato|jumper|boxer|fiat|citroen|peugeot|buscamper|campervan|kastenwagen|wohnmobil|camper)"
_DUTCH_VAN = r"(?:camper ?-?van|campervan|camper ?bus|buscamper|kastenwagen)(?= *(?:$|[|,/(-]|\d{3}\b))"
_FREE = (r"(?:(?<=hymer )|(?<=hymercar )|(?<=hymer-)|(?<=camper van )|(?<=campervan )|(?<=camper vans )|(?<=ducato )"
         r"|(?<=hymer car ))free")

_CONVERTERS = [
    _Converter("Hymer", r"hymer(?:[ -]?car)?|hymermobil|eriba", bus=
               rf"Free S={_FREE} ?s|free s(?= ?[67]00);Free={_FREE}|free(?= ?(?:540|600|602)\b);Grand Canyon S;*Grand Canyon;"
               r"Yellowstone;Redwood;Yosemite;Sierra Nevada;Ayers Rock;Sydney;Venture S;Fox;Camper Van="
               r"camper vans?(?= *(?:$|[|,/(-]|\d{3}\b))",
               other=r"B-Klasse=b ?-?(?:klasse|class)|b ?-?(?:ml|sl|mc)\b|bmc|bml|b ?-?\d{3} ?(?:mc|ml|sl|cl|dl)?;Exsis=exsis(?:[ -]?[ti])?;Tramp;"
               r"Duomobil;ML-T=ml ?-?[ti]|mlt|mli;Nova=(?:eriba )?nova;Touring=(?:eriba )?touring;T-Klasse=t ?-?klasse|t ?-?\d{3}"),
    _Converter("Knaus", r"knaus", bus=r"*Boxstar=box ?star;*Boxlife=box ?life;*Boxdrive=box ?drive;Boxtime",
               other=r"Van TI=van ?-?ti;Sky=sky ?(?:ti|wave|traveller|i);Sun=sun ?(?:ti|i|traveller);Live=l[i!]ve ?(?:ti|wave|i|traveller)?;"
               r"Tourer Van=tourer ?van;Tourer=tourer ?cuv;Südwind=sudwind;Sport;Azur;Deseo;Yaseo;E.Power"),
    _Converter("Weinsberg", r"weinsberg", bus=r"*CaraBus;*CaraTour;*CaraLife;Outlaw",
               other=r"*CaraCompact;*CaraLoft;*CaraSuite;*CaraCore;CaraHome;X-Cursion=x ?-?cursion;*CaraOne;*CaraCito;*CaraTwo"),
    _Converter("Adria", r"adria", bus=r"*SuperTwin=super ?twin;*Twin=twin(?= (?:(?:supreme|plus|axess|sports?|max|active) )?(?:\d{3}) ?s)|(?<=adria )twin"
               r"|twin(?= (?:supreme|axess));Twin;Active Base=active (?:base|pro|sport)",
               other=r"Matrix;Coral;Sonic;Compact;Altea;Aviva;Adora;Alpina;Astella;Action"),
    _Converter("Sun Living", r"sun ?living", bus=r"V=v ?\d{2};Van", other=r"S=s ?\d{2};A=a ?\d{2};Lido"),
    _Converter("Pössl", r"poe?ssl", "bus", bus=r"*2Win Plus=2 ?win plus;*2Win=2 ?win;*Roadcruiser;*Roadcamp;Roadstar;Roadmaster;"
               r"Trenta;Roadcar;Summit Prime;Summit Shine;Summit;*Campster;*Vanster;Duett;Citti;Vanline;Classic;4Family;Starline;Vantasy"),
    _Converter("Globecar", r"globe ?car", "bus", bus=r"*Globescout;*Campscout;*Roadscout;Trendscout;Familyscout;Pathfinder;Summit;Vario"),
    _Converter("Roadcar", r"road ?car", "bus"),
    _Converter("Clever", r"clever(?= (?:vans?|mobile|reisemobile?|tour|runner|celebration|flex|drive|duo|escape|city|free|move"
               rf"|\d{{3}}))|(?<=ducato )clever|(?<=jumper )clever|(?<=boxer )clever|(?<=possl )clever", "bus", strict=True,
               bus="Tour;Runner;Celebration;Flex;Drive;Duo;Escape;City;Free;Move"),
    _Converter("Bürstner", r"bue?rstner", bus=r"Lineo C=lineo ?c|lineo(?= ?(?:540|590|600|640)\b);Campeo C=campeo ?c;Campeo;"
               r"Eliseo C=eliseo ?c;Eliseo;Copa;Habiton;Papillon;Playa;Delfin C=delfin ?c;B66=b ?66;BC=bc ?\d{3,4}|bc;PC=pc(?= ?\d)",
               other=r"Ixeo;Lyseo;Nexxo;TravelVan;Delfin;Brevio;Aviano;Elegance;Averso;Premio;Signature;Limited;Harmony;"
               r"Lineo T=lineo ?[tf]"),
    _Converter("Dethleffs", r"dethleffs", bus="*Globetrail;*Globevan;Crosscamp",
               other=r"Trend;Pulse;Advantage;Esprit;Just=just ?(?:90|go|camp)?;Globebus;Globeline;Globetrotter;Alpa;Magic;C'go=c'?go;"
               r"C'joy=c'?joy;Camper=(?<=dethleffs )camper(?! ?van);Nomad;Beduin;Generation;Active;Eighty"),
    _Converter("Sunlight", r"sunlight", bus=r"Cliff;CV=cve?;V=v ?(?:540|600|640)", other=r"T=t ?\d{2,3};I=i ?\d{2,3};A=a ?\d{2,3};V=v ?\d{2};Ibex"),
    _Converter("Carado", r"carado", bus=r"Vlow;CV=cve?;Camper Van=camper ?-?van",
               other=r"T=t ?\d{3};I=i ?\d{3};A=a ?\d{3};V=v ?\d{3};C=c ?\d{3}"),
    _Converter("Malibu", r"malibu(?! ?(?:blau|blue|rot|red))", bus=r"Van Charming=van charming|charming;Genius;Diversity;Van=van|(?=6[04]0|540)",
               other=r"T=[ti] ?\d{3}"),
    _Converter("Carthago", r"carthago", bus="Malibu Van",
               other=r"C-Tourer=c ?-?tourer;Chic=chic;C-Compactline=c ?-?compactline;Liner=liner"),
    _Converter("Westfalia", r"westfalia(?! ?-?(?:trekhaak|ahk|anhang|fiets|trailer|towbar|fahrrad|haak|bike|afneembar|abnehmbar|kupplung))",
               "bus", bus="*Columbus;*Amundsen;*Sven Hedin;*James Cook;Jules Verne;*Club Joker;*Kelsey;*Kepler;*Meridian;Wave;Nugget"),
    _Converter("Karmann", r"karmann?(?: ?-?mobil)?", bus="Davis;Danny;Dexter;Duncan", other="Colorado;Ontario;Missouri"),
    _Converter("La Strada", r"la ?strada", bus="Avanti;Regent S;Regent", other="Nova"),
    _Converter("Chausson", r"chausson", bus=r"V=v ?\d{3}(?! ?-?ti);Twist;Road Line Van=van",
               other=r"S=[sxc] ?\d{3,4}|[67]\d\d[a-z]*(?! ?km);Titanium;Welcome;Flash"),
    _Converter("Challenger", r"challenger", bus=r"V=v ?\d{3};Vany=vany|van",
               other=r"S=[sxc] ?\d{3}|[23]\d\d[a-z]*(?! ?km);Graphite;Genesis;Mageo"),
    _Converter("Roller Team", r"roller ?team", bus="*Livingstone=livingstone[ -]?k?(?=\\d)|livingstone",
               other=r"Zefiro;Kronos;T-Line;Granduca;Auto-Roller;Pegaso;Triaca"),
    _Converter("CI", r"c\.?i\.?(?= (?:kyros|magis|riviera|horon|elliot|sinfonia))|caravans international", bus="*Kyros",
               other="Magis;Riviera;Horon;Elliot;Sinfonia"),
    _Converter("Rimor", r"rimor", bus="Horus", other="Seal;Evo;Kayak;Hygge;Super Brig"),
    _Converter("Rapido", r"rapido", bus=r"V=v ?\d{2};Van;Dreamer=dreamer|(?:fun |family )?d ?\d{2}", other=r"Serie=(?:6\d\d|[789]0?\d\d)[a-z]*(?!\d| ?km)|c\d{2};Distinction"),
    _Converter("Dreamer", r"dreamer(?= (?:fun|family|camper|d ?\d\d|cap|select|living|van|limited|\d))"
               r"|(?<=ducato )dreamer|(?<=jumper )dreamer|(?<=boxer )dreamer|(?<=fiat )dreamer|(?<=citroen )dreamer", "bus", strict=True,
               bus=r"Fun;Family;Cap Coast=cap ?(?:coast|land);Select;Living;D=d ?\d\d;Camper Five"),
    _Converter("Font Vendôme", r"font ?-?vendome", "bus"),
    _Converter("Campereve", r"campereve", "bus"),
    _Converter("Benimar", r"benimar", bus="*Benivan", other="Tessoro;Mileo;Sport;Cocoon;Amphitryon;Primero"),
    _Converter("Eura Mobil", r"eura ?mobil", bus=r"V=v ?\d{3};Van", other="Profila;Integra;Activa;Contura;Xtura"),
    _Converter("Forster", r"forster(?= (?:v|van|t|i|a|florida|camper|\d))|(?<=ducato )forster|(?<=fiat )forster", strict=True,
               bus=r"V=v ?\d{3};Van;Florida", other=r"T=[tia] ?\d{3}"),
    _Converter("Etrusco", r"etrusco", bus=r"CV=cve?;Camper Van=camper ?-?van",
               other=r"T=[tiav] ?\d{4}"),
    _Converter("Laika", r"laika", bus=r"Kosmo=kosmo(?= ?-?(?:5[.,]?4|6[.,]?[04]|camper ?-?van|van));Ecovip=ecovip(?= ?-?(?:540|600|6[34][05]|camper ?-?van|van))",
               other=r"Kosmo=kosmo ?(?:compact|[lhf]|\d{3});Ecovip=ecovip ?(?:[lh]|\d{1,3});Kreos"),
    _Converter("Ahorn", r"ahorn(?: camp)?", bus=r"Van=(?:camper ?-?|camp ?-?|big ?-?)?van", strict=False,
               other="Canada;Alaska;Eco;Western"),
    _Converter("VanTourer", r"van ?tourer", "bus", bus="Urban;Black Forest=black ?forest"),
    _Converter("CS Reisemobile", r"cs(?= (?:reisemobile?|independent|rondo|corona|encanto|luxor|amigo|duo))", "bus", strict=True,
               bus="Independent;Rondo;Corona;Encanto;Luxor;Amigo;Duo"),
    _Converter("Hobby", r"hobby(?= (?:nero|on ?tour|vantana|beachy|maxia|optima|siesta|toskana|van|de ?luxe|excellent|prestige|ontour|k ?[56]\d))", strict=True,
               bus=r"*Vantana=vantana(?: (?:de ?luxe|ontour|premium))?;Nero;Ontour Van=on ?tour van;Beachy Van=beachy van;Maxia Van=maxia van;K=k ?(?:55|60|65)",
               other=r"Beachy;Maxia;Optima;Siesta;Toskana;De Luxe;Excellent;Prestige;Ontour=on ?tour"),
    _Converter("Crosscamp", r"cross ?camp", "both", bus="Flex;Lite;Full;Elmnt;Explr;Advtr", other="Expdn"),
    _Converter("Tourne", r"tourne(?= (?:mobil|campers?|van))|tourne ?-?mobil", "bus", strict=True),
    _Converter("McLouis", r"mc ?louis", bus="Menfys", other=r"MC4=mc ?4?;Nevis;Carat;Sovereign"),
    _Converter("Mobilvetta", r"mobilvetta", bus="Admiral", other="K-Yacht;K-Silver;Krosser;Kea"),
    _Converter("Pilote", r"pilote(?= (?:c?v ?\d{3}|van|p ?\d{3}|g ?\d{3}|pacific|galaxy|foxy|atlas))", strict=True,
               bus=r"V=c?v ?\d{3};Van;Foxy Van;Atlas Trail=atlas(?: trail)?", other=r"P=[pg] ?\d{3}[a-z]*;Pacific;Galaxy"),
    _Converter("Giottiline", r"giotti ?line", bus="*Giottivan", other="Siena;Therry;Toscan"),
    _Converter("LMC", r"lmc", bus="*Innovan", other="Breezer;Cruiser;Explorer;Tourer;Vivo;Musica;Style;Sassino"),
    _Converter("Frankia", r"frankia", bus="Yucon", other="Platin;Titan;Neo;F-Line"),
    _Converter("Bravia", r"bravia(?= (?:mobile?|swan|van|\d))", "bus", strict=True),
    _Converter("Randger", r"randger", "bus"),
    _Converter("SpaceCamper", r"space ?camper", "bus"),
    _Converter("Flowcamper", r"flow ?camper", "bus"),
    _Converter("Terracamper", r"terra ?camper", "bus"),
    _Converter("Affinity", r"affinity(?= (?:camper|van|\d))", "bus", strict=True),
    _Converter("Panama", r"panama(?= (?:van|peak|p ?\d{1,2}))", "bus", strict=True),
    _Converter("Mooveo", r"mooveo", bus=r"Van", other=r"T=[ti] ?-?\d+"),
    _Converter("Roadfans", r"roadfans", "bus", bus="Hopper"),
    _Converter("Robeta", r"robeta", "bus", bus="Apollo;Helios;Adonis;Arion"),
    _Converter("Elnagh", r"elnagh", bus=r"E-Van=e-?van", other=r"T-Loft;Baron;Prince;Duke;King"),
    _Converter("Bavaria", r"bavaria(?= (?:[tiak] ?\d{3}|camper ?-?van|buscamper))", strict=True, bus=r"K=k ?\d{3}", other=r"T=[tia] ?\d{3}[a-z]*"),
    _Converter("VAN-Jorn", r"van[ -]?jorn", "bus"),
    _Converter("Mega Mobil", r"mega ?-?mobil", "bus", bus="Revolution"),
    _Converter("XGO", r"xgo", bus=r"X-Van=x-?van"),
    _Converter("Tonke", r"tonke", "bus"),
    _Converter("Ventje", r"e?-?ventje(?= (?:camper|vw|volkswagen|t6))", "bus", strict=True),
    _Converter("Reimo", r"reimo(?= (?:camper|ausbau|umbau|ombouw|trio|city ?van|multistyle))", "bus", strict=True),
    _Converter("Niesmann+Bischoff", r"niesmann", "other"),
    _Converter("Concorde", r"concorde(?= (?:credo|charisma|carver|liner|centurion))", "other", strict=True),
    _Converter("Itineo", r"itineo", "other"),
    _Converter("Wingamm", r"wingamm", "other"),
    _Converter("Fendt", r"fendt", "other"),
    _Converter("Tabbert", r"tabbert", "other"),
]
_BY_NAME = {c.name: c for c in _CONVERTERS}
# One pass over long texts; the detailed patterns only run when this finds something.
_ANY_BRAND = _rx("|".join(rf"(?P<c{i}>{c.brand.pattern})" for i, c in enumerate(_CONVERTERS) if not c.strict))

_MAKES = {
    "Fiat": r"fiat", "Citroën": r"citroen", "Peugeot": r"peugeot", "Volkswagen": r"volkswagen|vw|volkswagen nutzfahrzeuge",
    "Mercedes": r"mercedes(?:[ -]?benz)?|mb", "Ford": r"ford", "Renault": r"renault", "Opel": r"opel|vauxhall", "Nissan": r"nissan",
    "Toyota": r"toyota", "MAN": r"man(?= tge)|m\.a\.n\.?", "Iveco": r"iveco", "Hyundai": r"hyundai", "Maxus": r"maxus",
}
_MAKE_RX = [(k, _rx(rf"\b(?:{v})\b")) for k, v in _MAKES.items()]
# (make, label, pattern, safe without the make's name)
_VANS = [(mk, label, _rx(rf"\b(?:{p})\b"), safe) for mk, label, p, safe in [
    ("Fiat", "Ducato", r"(?:e-?)?ducato", 1), ("Fiat", "Talento", r"talento", 1), ("Fiat", "Scudo", r"scudo", 1), ("Fiat", "Doblo", r"doblo", 1),
    ("Citroën", "Jumper", r"jumper", 1), ("Citroën", "Jumpy", r"jumpy", 1), ("Citroën", "SpaceTourer", r"space ?tourer", 1),
    ("Citroën", "Berlingo", r"berlingo", 1),
    ("Peugeot", "Boxer", r"boxer", 0), ("Peugeot", "Expert", r"expert", 0), ("Peugeot", "Traveller", r"traveller", 0),
    ("Volkswagen", "Caddy", r"caddy", 1), ("Volkswagen", "Grand California", r"grand california", 1), ("Volkswagen", "California", r"california", 1),
    ("Volkswagen", "Crafter", r"crafter", 1), ("Volkswagen", "Multivan", r"multivan", 1), ("Volkswagen", "Caravelle", r"caravelle", 1),
    ("Volkswagen", "T7", r"t7", 0), ("Volkswagen", "T6.1", r"t ?6[.,]1", 1), ("Volkswagen", "T6", r"t6", 0),
    ("Volkswagen", "Transporter", r"transporter", 0), ("Volkswagen", "ID. Buzz", r"id\.? ?buzz", 1),
    ("Ford", "Nugget Plus", r"nugget ?-?plus", 1), ("Ford", "Nugget", r"nugget", 1), ("Ford", "Transit Custom", r"(?:transit|tourneo) custom", 1),
    ("Ford", "Transit", r"(?:e-?)?transit", 1), ("Ford", "Tourneo", r"tourneo", 1),
    ("Mercedes", "Marco Polo", r"marco ?polo", 1), ("Mercedes", "Sprinter", r"sprinter|w90[67]|w910", 1), ("Mercedes", "Vito", r"vito", 1),
    ("Mercedes", "V-Klasse", r"v ?-?(?:klasse|class)|v ?(?:220|250|300) ?d?", 0), ("Mercedes", "Viano", r"viano", 1), ("Mercedes", "EQV", r"eqv", 1),
    ("Renault", "Master", r"master", 0), ("Renault", "Trafic", r"trafic", 1), ("Renault", "Kangoo", r"kangoo", 1),
    ("Opel", "Movano", r"movano", 1), ("Opel", "Vivaro", r"vivaro", 1), ("Opel", "Zafira Life", r"zafira life", 1),
    ("Nissan", "NV200", r"e?-?nv ?200", 1), ("Nissan", "NV300", r"nv ?300", 1), ("Nissan", "NV400", r"nv ?400", 1),
    ("Nissan", "Primastar", r"primastar", 1), ("Nissan", "Interstar", r"interstar", 1),
    ("Toyota", "Proace", r"proace", 1), ("MAN", "TGE", r"tge", 1), ("Iveco", "Daily", r"daily", 0)]]
# These are campers by themselves, whoever built them.
_FACTORY = _rx(r"\b(?:(?:grand )?california|marco ?polo|nugget|space ?nomad|citroen holidays)\b(?! (?:beige|blue|blau|felgen|velgen))")

# ---------------------------------------------------------------- camper type

_BUS_WORD = _rx(
    r"\b(?:bus ?-?campers?|camper ?-?bus(?:se|je|sen|jes)?|kampeer ?bus(?:je)?|camping ?-?bus(?:se)?|campervans?|camper-vans?"
    r"|camper vans?(?= *(?:$|[|,.;:/(!-]|[4-7]\d\d\b|l\d|(?:mit|met|with|fur|for|automaat|automatik|te koop|zu verkaufen)\b))"
    r"|van conversion|campervan conversion|fourgons? amenages?|vans? amenages?|ausgebauter (?:kastenwagen|transporter|bus)"
    r"|(?:bulli|bus|bulli-)camper|micro ?-?campers?|mini ?-?campers?|kasten ?wohnmobile?|kawa)\b")
_PANEL = _rx(r"\b(?:kastenwagen|kastenwagens|bestelbus|busje|bus|bulli|panel van|fourgon)\b")
_OTHER_WORD = _rx(
    r"\b(?:half ?-?inte?gr\w+|semi ?-?inte?gr\w+|teil ?-?inte?gr\w+|voll ?-?inte?gr\w+|vol ?-?inte?gr\w+|alkoo?[fv]e?n?|alcoves?|alcoof"
    r"|capucines?|integriertes? (?:wohnmobil|reisemobil)|integraal(?: camper)?(?= *(?:$|[|,.;/(-]))|integraalcamper|camping-car integral"
    r"|(?:camping-car|camper) profile|profile (?:fiat|ford)|wohnkabine|absetzkabine|afzetunit|demountable|bakwagen|kofferaufbau)\b")
_CARAVAN = _rx(r"\b(?:wohnwagen|(?<!auto)caravans?|sleurhut|vouwwagen|vouwcaravan|faltcaravan|stacaravan|tiny ?house|mobilheim|mobile home)\b"
               r"(?! (?:center|centrum|service|dealer|international|stekker))")
_SIGN = _rx(r"(?:camper|kampeer|wohnmobil|reisemobil|motorhome|mobilhome|autocaravan|vanlife|camping-?car|\bwomo\b|\bcamping\b"
            r"|(?:selbst|camping|wohn)-?ausbau|zelfbouw|amenage)")
_TITLE_SIGN = _rx(r"\b(?:ausgebaut\w*|ausbau|umgebaut\w*|slaaphefdak|schlafdach)\b")
_BARE = _rx(
    r"(?:\b(?:geschikt|geeignet|ideal\w*|ideaal|perfect\w*|perfekt\w*|basis\w*|leuk|mooi|interessant|suitable)\b[ ,:]*(?:\w+ ){0,3}?"
    r"(?:voor|als|fur|zum|zur|om|for|as|tot|van)\b (?:\w+ ){0,4}?(?:camper|kampeer|wohnmobil|reisemobil|camping|motorhome|ausbau|umbau|vanlife)[\w-]*(?: ombouw| ausbau| umbau| te maken)?"
    r"|\b(?:camper|wohnmobil|camping)[ -]?(?:basis\w*|ready|projekt|project|ombouw mogelijk|umbau moglich|ausbau moglich)\b"
    r"|\bbasis\w* ?-? ?(?:camper|wohnmobil)\w*"
    r"|\b(?:om te bouwen|ombouwen|umbauen|ausbauen|um(?:zu)?bauen) (?:tot|zu|zum|naar)(?: \w+){0,2}? (?:camper|wohnmobil|buscamper|campervan|camper ?bus)\w*"
    r"|\b(?:noch |nog )?(?:nicht|niet) (?:ausgebaut|omgebouwd)\b)")
_EQUIP = [_rx(p) for p in (
    r"\b(?:slaapplaats\w*|schlafpl\w+|liegeflache|\w*bett(?:en)?|bed|bedden|couchages?|sleeps)\b",
    r"\b(?:\w*keuken\w*|\w*kuche\w*|kitchen|gaskocher|kochfeld|kookplaat|kooktoestel|spoelbak|spule|cuisine|kitchenette)\b",
    r"\b(?:koelkast|kuhlschrank|koelbox|kuhlbox|fridge|frigo|kompressorkuhl\w+)\b",
    r"\b(?:\w*toilet\w*|douche|dusche|nasszelle|porta ?potti|wassertank|frischwasser\w*|schoonwatertank)\b",
    r"(?:hef-?dak|aufstell-?dach|hub-?dach|schlafdach)")]

_RENT = _rx(r"(?<!niet )(?<!nicht )(?<!ex-)\b(?:te huur|zu vermieten|zu mieten|zur miete|vermietung|mieten|huren|a louer|location|for rent|for hire|rental"
            r"|verhuur|(?:per|pro|par) (?:dag|week|nacht|tag|woche|jour|night|day))\b")
_RENT_DESC = _rx(r"(?:€|eur|euro)? ?\d{2,4}(?:,-|,00)? ?(?:€|eur|euro)? ?(?:/|per|pro|par) ?(?:dag|nacht|tag|jour|night|day)\b"
                 r"|\b(?:wij verhuren|wir vermieten|ik verhuur|ich vermiete|vermiete)\b")
_SELL = _rx(r"\b(?:te koop|zu verkaufen|verkauf\w*|verkoop|ex-?verhuur|a vendre|for sale|huurkoop|ehemalig\w*|uit (?:de )?verhuur)\b")
_WANT = _rx(r"^\W*(?:gezocht|gesucht|suchen?|ich suche|wir suchen|zoek|ik zoek|wij zoeken|op zoek|wanted|looking for|cherche|recherche|gevraagd"
            r"|ankauf|wir kaufen|wij kopen|inkoop|achat)\b"
            r"|(?<!besitzer )(?<!eigenaar )(?<!zuhause )(?<!liebhaber )(?<!liefhebber )(?<!nachfolger )(?<!baasje )\b(?:gezocht|gesucht|wanted)\b")
_PARTWORD = (r"(?:\w*voortent|regal\w*|stellingkast\w*|(?:schwerlast|heck)?auszug\w*|uitschuifsysteem|ladekast\w*|lade(?:n|blok)?systeem|\w*vorzelt|\w*luifel|\w*markise|(?:elektrische )?fietsendrager|fahrradtrager|\w*matras(?:sen)?|\w*matratzen?|onderdelen|ersatzteile?"
             r"|\w*velgen|\w*felgen|(?:winter|zomer)?banden|\w*reifen|slaap-?hefdak|hefdak|aufstelldach|schlafdach|hubdach|ausbaumodul|camping ?-?box|camper ?-?box"
             r"|camper ?-?module?|inbouwset|ombouwset|ausbauset|\w*meubel\w*|mobel\w*|\w*stoel(?:en)?|drehkonsolen?|draaiconsole|draaiplateau|sitze?"
             r"|gordijn\w*|verdunk\w+|verduister\w+|thermo ?matten?|raamisolatie|dachtrager|dakdragers?|dakkoffer|heckbox|schmutzfanger|spatlappen"
             r"|trekhaak|anhangerkupplung|standheizung|standkachel|zonnepane\w+|solarpanel\w*|solaranlage|schaalmodel|modell?auto|miniatu\w+|lego|playmobil"
             r"|folder|brochure|prospekt|katalog|handleiding|betriebsanleitung|sleutelhanger|keukenblok|kuchenblock|stuur|lenkrad|bumper|stossstange"
             r"|koplamp\w*|scheinwerfer|motorblok|versnellingsbak|getriebe|fliegengitter|hordeur|dakraam|dachfenster|buscamper ?tent|bustent)")
_PART_START = _rx(rf"^\W*(?:(?:nieuwe?|neue?[rs]?|originele?|original|set|2|4|gebrauchte?|gebruikte?|thule|fiamma|reimo|dometic) ){{0,2}}{_PARTWORD}\b")
_PART_FOR = _rx(rf"\b{_PARTWORD}\b(?: \w+){{0,3}}? (?:voor|fur|for|pour|passend|passt|geschikt|t\.?b\.?v\.?)\b")
_BATCH = _rx(r"\b(?:partij|wisselend aanbod|(?:campers|buscampers|wohnmobile) (?:aangeboden|im angebot)|diverse (?:campers|buscampers|wohnmobile)|mehrere (?:camper|wohnmobile|kastenwagen))\b")
_MODELCAR = _rx(r"\b1[:/](?:18|24|43|87|64|32)\b|\b(?:modell?auto|schaalmodel|playmobil|lego)\b")

_BODY_OTHER = _rx(r"inte?gr|alko|alco|capucin|wohnwagen|(?<!auto)(?<!/)caravan|vouwwagen|aufstell(?:er|anhanger)|profile|sleurhut|mobilheim|stacaravan")
_BODY_BUS = _rx(r"bus ?-?camper|camper ?-?bus|kastenwagen|camper ?-?van|campingbus|camping ?-?bus|kampeerbus|bus ?model|panel ?van|fourgon|van amenage|van conversion|^vans?$")

# Parts of a description that talk about the seller or other vehicles say nothing about this one.
_KEYWORDS = _rx(r"(?:^|\n|[.!?] )\W*(?:zoekwoorden|zoektermen|trefwoorden|suchbegriffe|suchworter|stichworte?|keywords?|tags|schlagworte?r?|mots[ -]cles?"
                r"|search terms)\b(?:[^\n]|\n(?!\n))*")
_SENTENCE = _rx(r"(?<=[.!?]) +|\n+")
_DEALER = _rx(r"\b(?:dealer\w*|\w*handler|handelaar|importeur|specialist\w*|spezialist\w*|(?:wij verkopen|wir verkaufen|verkopen wij|verkaufen wir)(?! (?:hier |hiermit |nun |nu |heute |schweren herzens |wegen \w+ )*(?:unser(?:en?|es)?|dies\w*|ein(?:en?)?|den|das|die|onze|ons|deze|dit|een|de|het)\b)|ankauf|inkoop|inruil\w*|inzahlung\w*"
              r"|in zahlung|andere (?:campers|fahrzeuge|wohnmobile|modellen|modelle)|weitere (?:fahrzeuge|wohnmobile|modelle|angebote)|meer campers|unser sortiment|unserem sortiment|ons aanbod|onze voorraad"
              r"|merken (?:als|zoals)|marken wie|van merken|alle merken|aller marken|unsere marken|onze merken|showroom|vergleichbar|vergelijkbaar|ahnlich wie|similar to"
              r"|ausserdem bieten|ook leverbaar|occasions?centrum|tausch|ruil(?:en)?|ook (?:te huur|verhuur)|hersteller)\b")

# ---------------------------------------------------------------- equipment with negation

_SEP = _rx(r"[\n;•|!?*]|,(?!\d)|\.(?!\d)| - | \+ ")
_ITEM = (r"(?:vaste?|feste[rsn]?|eigen|eigene[rsn]?|losse|aparte|separate[rsn]?|extra|een|ein(?:e[rsnm]?)?|a|de|het|la|le|any|chemisch\w*|aanwezig|vorhanden(?:e[rsn]?)?"
         r"|verbaute[rsn]?|fest|\w*toilet\w*|wc|\w*douche|\w*dusche|shower|\w*keuken|\w*kuche|badkamer|bad|\w*heizung|\w*kachel|verwarming|heating|solar\w*|zonnepane\w*|\w*hefdak|\w*hochdach"
         r"|aufstell\w*|schlafdach|markise|luifel|airco|klima\w*|en|und|et|and|of|oder|or|ou|noch|ni|nor)")
_NEGATION = r"(?:geen|zonder|ohne|kein(?:e[rsnm]?)?|no|without|sans|pas de|niet|nicht|weder|not|heeft geen|nicht mit)"
_NEG = _rx(rf"\b{_NEGATION}(?:[ /&+-]+{_ITEM}){{0,5}}[ /&+:-]*$")
_EXCLUDED = _rx(rf"\b(?:exclusief|exklusive|excluding|zzgl)(?:[ /&+-]+{_ITEM}){{0,5}}[ /&+:-]*$")
_NEG_LIST = _rx(rf"\b{_NEGATION}(?:[ /&,-]+{_ITEM}){{1,6}}[ /&,-]*$")
_LIST_GOES_ON = _rx(r"^ ?,?(?: ?\w+,)* ?(?:of|oder|or|noch|ni|nor)\b")
_NEG_AFTER = _rx(rf"^\w*(?:[ /&]+{_ITEM}){{0,3}}[ :=(-]*(?:is |sind |ist |zijn )?(?:nein|nee|no|non|geen|keine?|niet|nicht|ontbreekt|ontbreken|fehlt|fehlen|n/a)\b(?! (?:gebru|benut|genut|verwend|used))")
_OPTION = _rx(
    r"(?:\b(?:\w*vorbereit\w*|\w*voorbereid\w*|vorrustung|vorgerustet|prepar\w*|pre-?wired|pre-?equip\w*|optional|optionaal|optioneel|en option|als optie|optie|option|mogelijk\w*|moglich\w*|possible"
    r"|auf wunsch|op aanvraag|gegen aufpreis|aufpreis|meerprijs|meerkosten|nachrust\w*|leverbaar|inbouwen|monteren|einbauen|te plaatsen|laten plaatsen|plaats voor|ruimte voor|platz fur|space for"
    r"|te bestellen|bestelbaar|erhaltlich|extra kosten|geschikt voor|geeignet fur|ready|onderdelen|anschluss\w* (?:\w+ )?fur|aansluiting\w* (?:\w+ )?voor)\b)")
_SURCHARGE = _rx(r"^\w*\W{0,3}(?:(?:voor|fur|for|ab|vanaf|pour|slechts|nur) )*(?:€|eur|euro(?! ?[456](?![\d.]))|\+ ?€) ?\d|^\w* (?:voor|fur|for|ab|vanaf|pour) (?:slechts |nur )?\d[\d.]* ?(?:€|eur)")
_LIST_LINES = r"(?: *[^\n ](?:[^\n.]|\.(?=\d))*|\s*\n[^\n]+(?:\n *[-•*+][^\n]*|\n[^\n]*(?:€|eur )[^\n]*)*)"
_OPTION_HEAD = _rx(r"(?:^|\n|\. )\W*[^\n:.]{0,30}\b(?:tegen meerprijs|gegen aufpreis|optional|optioneel|optionaal|en option|auf wunsch|niet inbegrepen|nicht enthalten)\b[^\n:.]{0,40}:" + _LIST_LINES
                   + r"|(?:^|\n|[.!] )\W*optional (?:mit|met|with)\b[^\n.]+"
                   r"|\b(?:kunnen|konnen|kan|kann|can)\b(?:(?!\b(?:is|zijn|ist|sind|en|und)\b)[^\n.:]){0,80}\b(?:voorzien|uitgerust|uitgebreid|ausgestattet|ausgerustet|nachgerustet|equipped|geleverd)"
                   r"(?: worden| werden)?(?: van| met| mit| with| um)?:?" + _LIST_LINES)

_HEFDAK = _rx(r"(?:hef-?dak(?!ken)|hef-?slaapdak|aufstell-?(?:schlaf-?)?dach|schlaf-?dach|hub-?dach|\bklappdach|\buitzetdak|\bslaapdak|\bpop ?-?up ?-?(?:roof|dak|dach|top)"
              r"|\bpop ?-?top\b|\b(?:elevating|lifting|raising|sleeping) roof|\btoit (?:relevable|levant)|\bdach aufstellbar)")
_HOOGDAK = _rx(r"(?:\bhoog ?-?dak|hoch-?dach(?! ?-?kombi)|\bhigh ?-?(?:roof|top)\b|\bverhoogd dak|\btoit haut|\bsuperhoog|\bhoge dak)")
_LH = _rx(r"\bl ?([1-5]) ?[/-]? ?h ?([1-4])\b")
_H = _rx(r"\bh ?([23])\b")
_H_CONTEXT = _rx(r"(?:dak|dach|hoogte|hohe|roof)[ :=(-]{0,3}h ?([23])\b|\bh ?([23]) ?-?(?:dak|dach|hoogte|hohe|roof)")
_LOWROOF = _rx(r"\b(?:normal-?dach|standaard ?-?dak|standard ?-?dach|laag ?-?dak|flach-?dach|standard roof|low roof|toit standard|serien-?dach)\b")

_WET = r"|\bnass-?zelle|\bnatte cel|\bwet ?-?room"
_PORTA = _rx(r"\bporta ?-?pott?i\b|\b(?:chemisch|draagbaar|mobiel|los)e? toilet|\b(?:camping|chemie)toilette|\btrenntoilette|\btrockentrenntoilette")
_TOILET = _rx(r"\b(?:\w{0,12}toilet(?:te|ten|ruimte|raum)?|wc|thetford|porta ?-?pott?i)\b(?! ?-?(?:papier|tas\b|tasche))" + _WET)
_SHOWER = _rx(r"(?<!outdoor )(?<!outside )(?<!externe )(?<!aussen-)(?<!buiten )(?<!aussen )\b(?:warmwater|warm|binnen|innen|ruimte|raum)?(?:douche|dusche|dusch(?:kabine|wanne|bad|raum)|douche(?:cabine|ruimte|bak)|shower)\b"
              r"(?! ?\(?(?:aussen|buiten|outside|im heck|am heck|exterieure))(?! met je)" + _WET)
_HEATING = _rx(
    r"(?:standheizung|standkachel|standverwarming|parkeerverwarming"
    r"|\b(?:diesel|gas|luft|umluft|warmluft|warmwasser|wohnraum|raum|fussboden)-?heizung\b|(?<!sitz-)(?<!scheiben-)(?<!lenkrad-)\bheizung\b(?! (?:der |fur )?(?:sitz|scheib|aussensp|lenk))"
    r"|\b(?:diesel|gas|nacht|heteluchts?|lucht)?-?kachel\b|(?<!stoel )(?<!stoelen )(?<!ruit )(?<!stuur )(?<!spiegel )(?<!stoel-)\bverwarming\b(?! (?:van de )?(?:stoel|voorruit|spiegel|stuur))|\b(?:gas|diesel|vloer|lucht|ring|circulatie|heteluchts?)verwarming\b"
    r"|\btruma\b(?! ?-?(?:aventa|saphir|airco|klima|mono|duo|inet|level|gas|boiler|therme|dak|cool|cp|regler))"
    r"|\bwebasto\b(?! ?-?(?:dak|dach|schui|schieb|airco|klima|koel|kuhl|hub|sonnen|panorama|cool))|\beberspa?e?cher\b|\bairtronic\b"
    r"|\b(?:night|parking|diesel|gas|cabin|blown air|independent) heat(?:er|ing)\b|\bchauffage (?:stationnaire|webasto|truma|diesel|gaz|autonome|independant|au gaz)|\bcombi ?[46](?: ?[de]h?)?\b(?= ?(?:heizung|kachel|verwarming)))")
_SOLAR = _rx(r"\b(?:solar(?:anlage|panell?s?|panele?n?|paneel|panelen|modul\w*|zellen?|dach|energie|system)?|zonne(?:paneel|panelen|cel|cellen|energie)|pv(?:-?anlage)?|photovoltaik\w*|panneaux? solaires?)\b"
             r"(?! ?-?(?:vorb|voorb|vorr|ready|glas|control|reflect|lamp|licht|leucht))")

_SEAT_HEAT = _rx(r"sitz-?heizung|stoel(?:en)?[ -]?verwarming|verwarmde? (?:voor)?stoelen|verwarmbare|seat heating|heated seats|sitzhzg|\bshz\b")
_OUT_SHOWER = _rx(r"(?:(?:aussen-?|buiten[ -]?)(?:douche|dusche)|(?:douche|dusche) (?:aussen|buiten)|(?:outdoor|outside|external) shower)[^\n,;.]{0,15}?(?:aan?sl?ui|anschluss|connection|vorb|voorb)")
_NOT_BUILT_IN = {k: _rx(rf"\b(?:geen|keine?) (?:\w+ )?(?:{v}) (?:verbaut|eingebaut|ingebouwd|aanwezig|vorhanden|installiert|gemonteerd|montiert)\b")
                 for k, v in (("toilet", r"toilet\w*|wc"), ("shower", r"douche|dusche"))}

_AUTO = _rx(r"(?<!klima)(?<!-)\b(?:(?:\d+ ?-?(?:gang|traps|stufen)?[ -]?)?(?:wandler-?|doppelkupplungs-?)?automatik(?:getriebe)?|(?:\d+ ?-?traps ?-?)?auto(?:maat|maatbak|matgetriebe)|automaten(?:getriebe)"
            r"|automatische (?:versnelling\w*|transmissie)|automatic (?:gear\w*|transmission)|(?:\d ?-?speed )(?:automatic|automaat)|boite (?:auto|automatique)|dsg|[79] ?g-?tronic|tiptronic|eat ?[68])\b"
            r"|\b\d+-?(?:gang|traps|stufen)-automatik\w*|\bwandler-automatik|\bautomatikgetriebe")
_AUTO_TITLE = _rx(r"(?<!stop-)(?<!stopp-)(?<!licht-)(?<!klima-)\b(?:automatic|automatique|automatik|automaat|autom?\.|autom(?=[, ]))(?! ?-?(?:tritt|trep|stufe|sat|tur|heck|markise|luifel|airco|klima|clim|licht|air|door|deur))")
_MANUAL = _rx(r"\b(?:handgeschakeld\w*|hand ?-?schakeling|handbak|schakelbak|schaltgetriebe|(?:\d ?-?gang ?-?)schaltung|schaltung:? manuell|manuell geschaltet|manuelles getriebe|manual (?:gear\w*|transmission)"
              r"|handschaltung|boite manuelle|getriebe:? manuell|\d ?-?gang ?-?(?:schaltgetriebe|handgeschakeld))\b")

_ELECTRIC = _rx(r"\b(?:elektrisch|elektro|electric|electrique|ev|strom|bev)\b")
_ELECTRIC_TEXT = _rx(r"\b(?:volledig elektrisch\w*|vollelektrisch\w*|100% (?:elektrisch|electric)|elektroantrieb|elektroauto|e-?transit|e-?vito|e-?ducato|e-?crafter|e-?nv ?200|eqv|id\.? ?buzz|fully electric)\b")
_HYBRID = _rx(r"\b(?:plug-?in ?-?)?(?:e?hybride?\b|hybrid-?antrieb)|\bphev\b")
_ENGINE_D = _rx(r"(?<![a-z])(?:multijet\w*|tdi|bitdi|blue ?hdi|hdi|tdci|ecoblue|cdi|dci|jtdm?|d-?4d|cdti|mjt)\b")
_ENGINE_P = _rx(r"(?<![a-z])(?:tsi|tfsi|ecoboost|puretech)\b")
_DIESEL = _rx(r"(?<!heizung )(?<!kachel )(?<!truma )(?<!webasto )(?<!webasto-)(?<!op )(?<!mit )\bdiesel\b(?! ?-?(?:heiz|stand|kachel|heat|verwarm|webasto|truma|tank))")
_PETROL = _rx(r"\b(?:benzine|benziner|benzin(?:motor)?|petrol|essence)\b(?! ?-?(?:kocher|brander|heiz|kachel))")

# ---------------------------------------------------------------- numbers

_WORDNUM = {"een": 1, "ein": 1, "one": 1, "twee": 2, "zwei": 2, "two": 2, "deux": 2, "drie": 3, "drei": 3, "three": 3, "trois": 3, "vier": 4, "four": 4,
            "quatre": 4, "vijf": 5, "funf": 5, "five": 5, "zes": 6, "sechs": 6, "zeven": 7, "sieben": 7}
_N = r"(?<![\d.,])(\d|twee|zwei|two|deux|drie|drei|three|trois|vier|four|quatre|vijf|funf|five|zes|sechs|zeven|sieben)"
_RANGE = r"(?: ?(-|/|\+|tot|bis|a|to|of|oder) ?(\d)(?!\d))?"
_ADJ = r"(?: ?x)?[ -](?:(?:vaste|feste|volwaardige|vollwertige|echte|ruime|comfortabele|komfortable|zugelassene|eingetragene|gehomologeerde|goedgekeurde|wettelijke|isofix|full|fixed)[ -]){0,2}"
_BED_W = r"(?:slaap ?-?pl(?:aats(?:en)?|ek(?:ken)?|\.)?|schlaf ?-?pl(?:atze?n?|\.)|berths?|sleeping (?:places|berths)|(?:places? (?:de )?)?couchages?|slaper|schlafer)"
_SEAT_W = r"(?:zit ?-?pl(?:aats(?:en)?|\.)?|sitz ?-?pl(?:atze?n?|\.)|gordel ?-?plaatsen|gordels|gurt ?-?platze?n?|(?:belted |travel )?seats|places (?:assises|carte grise|route)|-?sitzer|sitze mit gurt(?:en)?|(?<=\d-)sitze(?! ?-?heiz)|-?zitter|anschnallplatze)"
_BOTH_W = r"(?:zit|slaap|sitz|schlaf)[- ]* ?(?:en|und|/|&|\+) ?(?:zit|slaap|sitz|schlaf) ?-?pl\w*"
_PARTIAL = _rx(r"^,? ?(?:\(?(?:im|in|onder|boven|oben|unten|beneden|achterin|achter|hinten|vorne|voorin|voor|auf|op|beim|im)\b)(?! (?:gebruik|totaal|total|kenteken))")
_EXTRA = _rx(r"(?:extra|zusatzlich\w*|weitere|additional|optional\w*|optioneel|mogelijk\w*|aufpreis|meerprijs|\+) ?$")


def _count_rx(word):
    return (_rx(rf"{_N}{_RANGE}{_ADJ}?(?:{word})(?![a-z])"),
            _rx(rf"\b(?:{word}|sleeps|slaapt)(?: \([^)\n]{{0,15}}\)| met gordels?| mit gurt(?:en)?)?[ :=]{{1,3}}(?:max\.? |voor )?(\d)(?![\d.,]\d|\d| ?(?:x|cm|m)\b){_RANGE}(?! ?(?:{word}))"))


_BEDS, _SEATS, _BOTH = _count_rx(_BED_W), _count_rx(_SEAT_W), _rx(rf"{_N} ?(?:{_BOTH_W})")
_SLEEP_PERSONS = _rx(r"(?:hefdak|hefbed|aufstelldach|schlafdach|hubbett|slaapt|schlafen|slapen|slaapruimte)\W{1,3}(?:voor |fur )?([4-6]) ?-?pers|\b([4-6]) ?-?pers\w* (?:slapen|schlafen)")
_SEATS = (_SEATS[0], _rx(_SEATS[1].pattern.replace("|sleeps|slaapt", "")))

_NUM = r"(?<![\d.,])(\d{1,2}[.,]\d{1,3}|\d{1,2}[.,]\d{3}|\d{3,4})(?![\d]|[.,]\d)"
_UNIT = r"(?: ?(mm|cm|m|mtr|meters?|metern?|metres?|metre)\b\.?)?"
_LABEL = (r"\b(?:(?:fahrzeug|gesamt|voertuig|opbouw|totale?|buiten|aussen|auto|bus|camper|wagen|overall|aufbau|total) ?-?)?"
          r"(?:lange|laenge|lengte|lang|length|longueur)(?: (?:hors tout|totale|over alles|uber alles|gesamt|totaal|ca|voertuig|camper|fahrzeug|auto|buiten|total))*")
_LEN_LABEL = _rx(rf"{_LABEL}((?:[ :=~()./|*-]|ca|circa|is|ist|van|von|von nur|slechts|nur|breite|breedte|hohe|hoogte|height|width|largeur|hauteur|bxh|b|h|l|m|mm|cm|in|maar|only|x|\n){{1,24}}){_NUM}{_UNIT}")
_LEN_DIMS = _rx(rf"{_NUM}{_UNIT} ?(?:\((?:l|lange|lengte)\) ?)?[x*/] ?{_NUM}{_UNIT} ?(?:\((?:b|w|breite|breedte)\) ?)?(?:[x*/] ?{_NUM}{_UNIT})?")
_LEN_LB = _rx(rf"\bl ?[:=]? ?{_NUM}{_UNIT}[ ,;/x|-]{{0,5}}(?:b|w|br) ?[:=.]? ?\d")
_LEN_POST = _rx(rf"{_NUM} ?(mm|cm|m|mtr|meters?|metern?|metres?)\b[ .(]{{0,2}}(?:lang|lange|lengte|long|length|de long|de longueur|laenge|voertuiglengte|gesamtlange|totale lengte|l\))(?![a-z])")
_LEN_BARE = _rx(rf"{_NUM} ?(cm|m|mtr|meters?|metern?|metres?|mm)\b(?! ?(?:sq|cub|/))")
_LEN_FR = _rx(r"(?<![\d.,])([4-7]) ?m ?(\d{2})\b")
_LEN_BAD = _rx(r"bed|bett|slaap|schlaf|liege|matra|luifel|markise|awning|store|zelt|tent|laad|lade|radstand|wielbasis|wheelbase|empattement|garage|innen|binnen|keuken|kuche|tisch|kabel"
               r"|draaicirkel|wendekreis|turning|couchage|cargo|fiets|fahrrad|trailer|anhanger|stehhohe|stahoogte|breedte|breite|hoogte|hohe|width|height|largeur|hauteur|diepte|tiefe|parkplatz|parkeer|stellplatz|oprit")
_LEN_UNDER = _rx(r"(?:\b(?:unter|onder|under|minder dan|weniger als|less than|moins de|bis|tot|max\.?|maximaal|maximal|ab|vanaf|tussen|zwischen|pro|per)\b(?: de| den| zu| 2| \d[,.]\d+ (?:en|und))?|<) ?$")
_LEN_OKWORD = _rx(r"\b(?:nur|slechts|maar|only|compact\w*|kompakt\w*|korte?|kurz\w*|just|handliche?|wendbare?)\W+(?:ca\.? |\w+ )?$")
_KNOWN_LENGTHS = {496, 541, 599, 600, 636, 540, 593, 594, 598, 490, 514, 530, 534, 684}

_SIZE_NO = _rx(r"(?<![\d.,€])(?<!€ )(?:(?<![a-z0-9])|(?<=\b[rvc])|(?<=\b[cf]v)|(?<=\bcve)|(?<=\bgt))(540|541|599|600|601|602|630|636|640|641|680)(?!\d|[.,]\d| ?(?:kg|cm|km|mm|eur|€|ps|pk|kw|hp|w\b|ah|wp|watt|,-|liter|l\b|nm))")
_DUCATO_SIZE = {540: 541, 541: 541, 599: 599, 600: 599, 601: 599, 602: 599, 630: 636, 636: 636, 640: 636, 641: 636}
_SIZED = {"Hymer", "Pössl", "Globecar", "Roadcar", "Clever", "Knaus", "Weinsberg", "Adria", "Bürstner", "Dethleffs", "Sunlight", "Carado", "Malibu",
          "Etrusco", "VanTourer", "Westfalia", "Laika", "Crosscamp", "Forster", "LMC", "Roadfans", "Hobby"}
_L_LENGTH = dict(facts_lengths.BASE_VANS, TGE={3: 599, 4: 684})   # base model -> L number -> cm
_L_ONLY = _rx(r"(?<![a-z0-9])l ?([1-4])(?: ?[/-]? ?h ?[1-4])?\b(?! ?(?:x|liter))")
_LWB = _rx(r"\b(?:langer radstand|lange wielbasis|lwb|l2(?: ?h\d)?|lang radstand)\b")
_MB_SIZE = _rx(r"\b(extra ?-?lang|xl|kompakt|compact|lang)\b")
_MODEL_NO = _rx(r"^ ?-?(?:(?:plus|supreme|prime|sports?|axess|max|edition|van|deluxe|de luxe|active|revolution|evolution|tour|advantage)[ -])?-?([rvck]{0,2} ?-?[4-7]\d\d)(?!\d|[.,]\d| ?(?:km|cm|mm|pk|ps|kw|kg|hp|w\b|ah|€|eur))")


def _cm(num, unit, labelled=False):
    """'5,41' m / '541' cm / '5.413' mm -> cm, or None when it can't be a vehicle length."""
    unit = (unit or "").strip()
    if unit in ("mm",):
        n = float(re.sub(r"[.,]", "", num)) / 10
    elif unit == "cm":
        n = float(num.replace(",", "."))
    else:
        n = float(num.replace(",", "."))
        if "." in num or "," in num or unit:
            n *= 100
        elif n >= 2000:
            n /= 10
    n = round(n)
    return n if 400 <= n <= (1200 if labelled else 800) else None


def _around(text, start, end, before=70, after=60):
    """The words before and after a hit, within its own clause."""
    return _SEP.split(text[max(0, start - before):start])[-1], _SEP.split(text[end:end + after])[0]


def _says(rx, text, fee=True):
    """1 when the text states it, 0 when it denies it, None when it is silent, contradictory or only an option."""
    yes = no = False
    for m in rx.finditer(text):
        s, e = m.span()
        before, after = _around(text, s, e)
        if _NEG.search(before) or _NEG_AFTER.search(after):
            no = True
        elif _LIST_GOES_ON.search(text[e:e + 40]) and _NEG_LIST.search(text[max(0, s - 70):s]):
            no = True
        elif _EXCLUDED.search(before) or _OPTION.search(before[-40:]) or _OPTION.search(after[:40]) or (fee and _SURCHARGE.search(after)):
            continue
        else:
            yes = True
    return None if yes == no else int(yes)


def _stated(title, text, rx):
    found = _says(rx, title)
    return found if found is not None else _says(rx, text)


def _flag(value):
    if value is None or value == "":
        return None
    if isinstance(value, str):
        v = _fold(value).strip()
        return 0 if v in ("0", "nee", "nein", "no", "non", "geen", "false", "-") else 1 if v in ("1", "ja", "yes", "oui", "true") else None
    return int(bool(value))


def _site_flag(value, rx, lookalike, head, text):
    """The site's own field, unless the text shows it was ticked for something else (seat heating, an outdoor shower)."""
    flag = _flag(value)
    if flag is None:
        return _stated(head, text, rx)
    if flag and lookalike and lookalike.search(text) and _stated(head, text, rx) is None:
        return None
    return flag


def _small_int(value):
    m = re.search(r"\d+", str(value)) if value is not None and not isinstance(value, bool) else None
    n = int(m[0]) if m else 0
    return n if 1 <= n <= 9 else None


def _clean(text):
    """Description without keyword lists and lists of extras for a fee; and the same without talk about other vehicles."""
    text = _OPTION_HEAD.sub("\n", _KEYWORDS.sub("\n", text))
    own = "\n".join(s for s in _SENTENCE.split(text) if not _DEALER.search(s))
    return text, own


# ---------------------------------------------------------------- the separate facts

def _raw_make(raw):
    """(van make, converter) from the site's make field."""
    make = _fold(raw.get("make")).strip()
    if not make:
        return "", ""
    conv = next((c.name for c in _CONVERTERS if c.alias.match(make) or _fold(c.name) == make), "")
    base = next((k for k, rx in _MAKE_RX if rx.match(make) or _fold(k) == make), "")
    return base, "" if base and not conv else conv


def _first_lines(conv, text):
    """(bus line, other line) as (label, match) or None, for one converter."""
    def first(lines):
        return next(((label, m) for label, rx, _ in lines if (m := rx.search(text))), None)
    return first(conv.bus), first(conv.other)


def _converter(raw_conv, title, model, head, own):
    """The converter, and where its name or model line ends in the head text."""
    if raw_conv:
        own_make = _BY_NAME[raw_conv]
        if _first_lines(own_make, head) == (None, None):
            solo = [c for c in _CONVERTERS if c is not own_make and any(rx.search(title) for _, rx, _ in c.solo)]
            if len(solo) == 1:
                return solo[0]   # some sites file Etrusco and Carado under their owner Hymer
            inside = [c for c in _CONVERTERS if c is not own_make and not c.strict and c.brand.search(head)]
            if len(inside) == 1 and _first_lines(inside[0], head) != (None, None):
                return inside[0]
            if len(inside) == 1 and inside[0].brand.match(model):
                return inside[0]
            if not own_make.brand.search(title) and any(c.brand.search(title) for c in inside):   # a wrongly chosen make
                return _converter("", title, model, title, "") or own_make
        return own_make
    best = None
    for c in _CONVERTERS:
        m = c.brand.search(head)
        if m and _NEG.search(head[max(0, m.start() - 30):m.start()]):
            continue
        if m:
            bus, other = _first_lines(c, head)
            rank = (0 if bus or other else 1, m.start())
            if best is None or rank < best[0]:
                best = (rank, c)
    solo = [c for c in _CONVERTERS if any(rx.search(head) for _, rx, _ in c.solo)] if not best or best[0][0] else []
    if len(solo) == 1:
        return solo[0]
    if best:
        return best[1]
    if solo or _FACTORY.search(head):   # a California or Marco Polo: other makers in the text are not about this one
        return None
    found = {}
    for m in _ANY_BRAND.finditer(own):
        found.setdefault(int(m.lastgroup[1:]), m.end())
    if not found or len(found) > 2:
        return None
    lined = []
    for i, end in found.items():
        c = _CONVERTERS[i]
        near = own[max(0, end - 25):end + 45]
        if any(rx.search(near) for _, rx, _ in c.bus + c.other):
            lined.append(c)
    if len(lined) == 1:
        return lined[0]
    only = _CONVERTERS[next(iter(found))] if len(found) == 1 else None
    if only and only.name == "Westfalia" and not re.search(r"(?:ausbau|ombouw|umbau|von|by|door) westfalia|westfalia ?-?(?:ausbau|ombouw|umbau)", own):
        return None
    return only


_MAKE_WORD = r"(fiat|citroen|peugeot|ford|mercedes|volkswagen|vw|renault|opel|toyota|iveco|nissan)"
_BASE_LABEL = _rx(rf"\b(?:merk motor|automerk(?: camper)?|onderstel|chassis|basis(?:fahrzeug|voertuig)?|fahrgestell|porteur) ?: ?{_MAKE_WORD}\b")
_BASE_ENGINE = _rx(rf"\b{_MAKE_WORD}(?: \d[.,]\d{{1,3}}(?: ?(?:l|cc))?)? (?:multijet|mjet|mtj|blue ?hdi|hdi|tdci|ecoblue|tdi|cdi|dci)\b")


_MAKE_ANY = _MAKE_WORD[:-1] + "|man)"
_BASE_TEXT = [_rx(p) for p in (
    rf"\b(?:fahrgestellhersteller|fahrwerk|antrieb|motor ?/ ?chassis|chassis ?[/-] ?motor)[ *]*: ?{_MAKE_ANY}\b",
    rf"\bchassis\W{{0,8}}marke: ?\w+(?:[ -]\w+)?\W{{1,8}}modell: ?{_MAKE_ANY}\b",
    rf"\bauf(?: \w+){{0,2}} {_MAKE_ANY}[ -]basis\b", rf"\bauf {_MAKE_ANY} fahrwerk\b", rf"\b{_MAKE_ANY} basis-?fahrzeug\b",
    rf"\b(?:onderstel|chassis|basis) (?:is |komt )?van (?:het |de )?(?:merk )?{_MAKE_ANY}\b",
    rf"\b{_MAKE_ANY}(?:[ -](?:ducato|jumper|boxer|transit|sprinter|master|crafter))? ?-?(?:chassis|onderstel|cabine|garantie|infotainment|captain|fahrgestell|basis(?:fahrzeug)?)",
    rf"\b(?:op basis van|auf basis|gebaseerd op|opgebouwd op|aufgebaut auf|based on)(?: des| der| eines| een| de| a| the| het)?(?: nieuwe| neuen)? {_MAKE_ANY}\b",
    rf"\b(?:pakket|paket|airco(?:nditioning)?|cabine ?airco\w*) {_MAKE_ANY}\b",
    rf"\b{_MAKE_ANY} (?:ducato |jumper |boxer |transit |sprinter |master )?[123][.,]\d ?(?:l |liter |m-?jet|multijet|bluehdi|hdi|jtd|tdci|ecoblue|\d{{3}} ?pk)",
    rf"\b{_MAKE_ANY} \d{{2,3}} ?(?:pk|ps|hp)\b",
    # 'Citroen Light 3,5t 2,2l 140PS'
    rf"\b{_MAKE_ANY}(?: (?:light|heavy|maxi|l))?(?: 35)?(?: 3[.,]5 ?t)?(?: (?:light|heavy|maxi))?(?: \d[.,]\d ?l?)?(?: (?:light|heavy|maxi))?"
    r"(?: automat(?:ik)?)?(?: \d{2,3} ?kw ?/)? ?1[1-9]\d ?(?:ps|cv|pk)\b")]


def _named_base(own):
    """The van make the text states for this vehicle: 'Merk motor: Fiat', 'Citroen 2.2 BlueHDi'; and whether it was labelled."""
    for rx in (_BASE_LABEL, _BASE_ENGINE):
        found = {next(k for k, make in _MAKE_RX if make.match(m[1])) for m in rx.finditer(own)}
        if len(found) == 1:
            return found.pop(), rx is _BASE_LABEL
    found = {next((k for k, make in _MAKE_RX if make.match(m[1])), "MAN") for rx in _BASE_TEXT for m in rx.finditer(own)}
    if len(found) == 1:
        return found.pop(), False
    return "", False


def _van(raw_base, head, own):
    """(make, model label, was it in the title or the site's fields). A model only counts with a fitting make."""
    named, labelled = _named_base(own)
    if labelled and raw_base and named != raw_base and not any(k == raw_base and rx.search(head.split(" | ")[0]) for k, rx in _MAKE_RX):
        label = next((n for mk, n, rx, _ in _VANS if mk == named and rx.search(own)), "")
        return named, label, True
    makes = [(m.start(), k) for k, rx in _MAKE_RX if (m := rx.search(head))]
    make = raw_base or (min(makes)[1] if makes else "")
    label = ""
    for mk, name, rx, safe in _VANS:
        m = rx.search(head)
        if m and (mk == make or (safe and not raw_base)):
            if make and mk != make and len(makes) > 0 and not raw_base and mk not in {k for _, k in makes}:
                continue
            make, label = mk, name
            break
    if make:
        if not label:
            near = [n for mk, n, rx, _ in _VANS if mk == make and rx.search(own)]
            if near and len(near) < 3 and (not near[1:] or near[0].startswith(near[1])):
                label = near[0]
            return make, label, bool(raw_base or makes)
        return make, label, True
    if named:
        return named, next((n for mk, n, rx, _ in _VANS if mk == named and rx.search(own)), ""), False
    hits = {}
    for mk, name, rx, safe in _VANS:
        if safe and name not in ("California", "Caddy", "Caravelle") and (m := rx.search(own)):
            hits.setdefault(mk, name)
    if len(hits) > 1:
        m = re.search(r"(?:basis\w*|chassis|onderstel|aufbau auf|opgebouwd op|based on|unterbau)[ :=-]+(?:van |von |een |einem |op |auf |is )*(?:\w+[ -]){0,2}?(ducato|jumper|boxer|crafter|transit|sprinter|master|tge|trafic|vito)", own)
        hits = {mk: n for mk, n in hits.items() if m and m[1] in n.lower()}
    if len(hits) == 1:
        mk, name = next(iter(hits.items()))
        return mk, name, False
    return "", "", False


_SMALL_VANS = {"Caddy", "California", "T7", "T6.1", "T6", "Transporter", "Multivan", "Caravelle", "ID. Buzz", "Nugget", "Nugget Plus", "Transit Custom", "Tourneo",
               "Marco Polo", "Vito", "V-Klasse", "Viano", "EQV", "Trafic", "Kangoo", "Vivaro", "Zafira Life", "NV200", "NV300", "Primastar", "Proace",
               "Talento", "Scudo", "Doblo", "Jumpy", "SpaceTourer", "Berlingo", "Expert", "Traveller"}

# Dealers also file ordinary vans under "Camper: Panel van". These models and words point to a work van or a people carrier.
_VAN_BODY = _rx(r"panel ?van|kastenwagen")
_WORK_VAN = _rx(r"\b(?:kangoo|express|doblo|scudo|jumpy|expert|berlingo|partner|combo|caddy cargo|citan|rapid|kasten|cargo|sortimo|trennwand"
                r"|werkstatt\w*|rollstuhl\w*|kuhl(?:wagen|kasten|fahrzeug)|pritsche|doka)\b")


def _is_junk(raw, title, own):
    """Parts, rentals and wanted ads."""
    price, mileage = raw.get("price"), raw.get("mileage")
    if _WANT.search(title) or _MODELCAR.search(title):
        return True
    cheap = price is None or price < 8000
    if _RENT.search(title) and not _SELL.search(title) and (cheap or re.search(r"\bte huur|zu vermieten|a louer|for rent", title)):
        return True
    if cheap and _RENT_DESC.search(own):
        return True
    if price is None and not mileage and not raw.get("year") and _BATCH.search(f"{title}\n{own}"):
        return True
    vehicle = (mileage or 0) > 500 or not cheap
    return not vehicle and bool(_PART_START.search(title) or _PART_FOR.search(title))


def _denied(rx, text):
    """First hit of rx that is not negated ('geen halfintegraal')."""
    for m in rx.finditer(text):
        if not re.search(r"\b(?:geen|kein\w*|nicht|niet|no|not|statt|instead of|i\.p\.v\.)(?: \w+)?[ -]*$", text[max(0, m.start() - 25):m.start()]):
            return m
    return None


def _camper_type(raw, title, head, own, conv, van_make, van_label, van_in_head):
    if _is_junk(raw, title, own):
        return "other"
    bare_head = _BARE.sub(" ", head)
    body = _fold(raw.get("body")).strip()
    body_bus = bool(body and _BODY_BUS.search(body))
    body_other = bool(body and not body_bus and _BODY_OTHER.search(body))
    bus_line, other_line = _first_lines(conv, head) if conv else (None, None)
    if conv and not (bus_line or other_line) and not conv.brand.search(head):
        near = own if len(own) < 4000 else own[:4000]
        for m in conv.brand.finditer(near):
            bus_line, other_line = _first_lines(conv, near[m.start():m.end() + 30])
            break
    factory = bool(_FACTORY.search(bare_head)) and not (conv and conv.kind == "both")
    sign = bool(_SIGN.search(bare_head) or _TITLE_SIGN.search(bare_head))
    camper_body = bool(body and _SIGN.search(body))
    bus_word = bool(_BUS_WORD.search(bare_head)) or bool(_PANEL.search(bare_head) and (conv and conv.kind != "other" or sign))
    other_word = _denied(_OTHER_WORD, head) or (_denied(_CARAVAN, title) if not bus_word else None)
    is_bus = bool(bus_line or factory or (conv and conv.kind == "bus"))
    is_other = bool((other_line and not bus_line) or (conv and conv.kind == "other"))

    if body_other:
        return "other"
    if is_other or (other_word and not is_bus and not bus_word):
        return "other"   # a model or title this explicit beats a wrongly chosen category
    if body_bus and not (conv or sign or bus_word) and _VAN_BODY.search(body) and _WORK_VAN.search(title):
        bare_own = _BARE.sub(" ", own)
        if not (raw.get("beds") or _SIGN.search(bare_own) or any(rx.search(bare_own) for rx in _EQUIP)):
            return "other"
    if body_bus or is_bus:
        return "bus"
    if bus_word:
        return "unknown" if other_word else "bus"

    bare_own = _BARE.sub(" ", own)
    text_bus = bool(_BUS_WORD.search(bare_own)) or bool(conv and _PANEL.search(bare_own) and re.search(r"\bkastenwagen", bare_own))
    text_other = bool(_denied(_OTHER_WORD, own))
    if van_label in _SMALL_VANS and not text_other and (sign or camper_body or conv):
        return "bus"   # no semi-integrated campers exist on these, apart from the model lines handled above
    if conv:
        return "bus" if text_bus and not text_other else "other" if text_other and not text_bus else "unknown"
    if van_label or (van_make and van_in_head):
        if text_other:
            return "unknown" if text_bus else "other"
        equipment = sum(bool(rx.search(own)) for rx in _EQUIP)
        camper = sign or (bool(_SIGN.search(bare_own)) and equipment >= 1) or equipment >= 2
        if van_label:
            return "bus" if camper or (camper_body and text_bus) else "unknown" if camper_body else "other"
        return "bus" if text_bus and camper else "unknown"
    if text_bus and not text_other and sign:
        return "bus"
    return "unknown"


def _candidates(text, in_title):
    """Every length the text states for the vehicle, most explicit first."""
    def bad(s):
        return _LEN_BAD.search(re.split(r"[\n;,(](?!\d)", text[max(0, s - 28):s])[-1])

    labelled, other = [], []
    for m in _LEN_LABEL.finditer(text):
        # 'Länge Bett 196', 'bed lengte 200', 'unter 6 m Länge 5,41'
        if _LEN_BAD.search(re.split(r"[\n;,.](?!\d)", text[max(0, m.start() - 18):m.start()])[-1]):
            words = re.split(r"[\n;,.](?!\d)", text[max(0, m.start() - 18):m.start()])[-1]
            if not re.search(r"\d ?(?:cm|m|mm)?[ .)]*$", words):
                continue
        tail = text[m.end():m.end() + 16]
        if re.match(r" ?-?(?:bett|bed|markise|luifel|laad|lade|rad|liege|matras|matratze)", tail):
            continue
        cm = _cm(m[2], m[3], True)
        if cm:
            labelled.append(cm)
    for m in _LEN_LB.finditer(text):
        cm = _cm(m[1], m[2])
        if cm and not bad(m.start()):
            labelled.append(cm)
    for m in _LEN_DIMS.finditer(text):
        unit = m[2] or m[4] or m[6]
        length, width = _cm(m[1], m[2] or unit), _plain_cm(m[3], m[4] or unit)
        height = _plain_cm(m[5], m[6] or unit) if m[5] else None
        if length and width and 170 <= width <= 245 and (height is None or 170 <= height <= 340) and not _LEN_BAD.search(
                re.sub(r"breite|breedte|hohe|hoogte|height|width|largeur|hauteur", "", text[max(0, m.start() - 20):m.start()])):
            labelled.append(length)
    for m in _LEN_POST.finditer(text):
        whole = re.fullmatch(r"\d", m[1])
        cm = _cm(m[1], m[2])
        if cm and not whole and not bad(m.start()) and not _LEN_UNDER.search(text[max(0, m.start() - 20):m.start()]):
            labelled.append(cm)
    if labelled:
        return labelled
    for m in _LEN_FR.finditer(text):
        if not bad(m.start()) and not _LEN_BAD.search(re.split(r"[\n;,/|]", text[m.end():m.end() + 18])[0]):
            other.append(int(m[1]) * 100 + int(m[2]))
    for m in _LEN_BARE.finditer(text):
        cm, before = _cm(m[1], m[2]), text[max(0, m.start() - 24):m.start()]
        after = re.split(r"[\n;,.|(]", text[m.end():m.end() + 18])[0]
        if not cm or cm > 760 or bad(m.start()) or _LEN_BAD.search(after) or _LEN_UNDER.search(before):
            continue
        if re.match(r" ?[x*]", after) or re.search(r"[x*] ?$", before):
            continue
        if in_title or cm in _KNOWN_LENGTHS or _LEN_OKWORD.search(before):
            other.append(cm)
    return other


def _plain_cm(num, unit):
    n = float(num.replace(",", "."))
    if unit == "mm":
        return float(re.sub(r"[.,]", "", num)) / 10
    if "." in num or "," in num:
        return n * 100 if n < 15 else n
    return n / 10 if n >= 1000 else n


def _title_year(head):
    years = set(re.findall(r"\b20[12]\d\b", head))
    return int(years.pop()) if len(years) == 1 else None


def _model_length(head, own, conv, line, make, label, year):
    """Known length of this exact model, or None when it exists in several lengths and the advert doesn't say which."""
    sizes = {int(m[1]) for m in _SIZE_NO.finditer(head)}
    name = conv.name if conv else ""
    listed, cm = facts_lengths.by_name("Dreamer" if name == "Rapido" and line == "Dreamer" else name, head, make)
    if listed:
        return cm
    if line in ("Copa", "Playa", "Delfin C", "Roadstar", "Yellowstone", "SuperTwin", "Maxia Van"):
        return None
    if line in ("Free S", "Grand Canyon S", "Venture S"):
        return 593 if sizes == {600} else None
    if name == "Hymer" and line == "Free" and make == "Mercedes":
        return 593 if sizes == {600} else None
    if name == "Hobby":
        m = re.search(r"\b(?:k ?)?(60|65)\b(?! ?(?:years|jahre|jaar|%))", head) if line in ("Vantana", "K", "Nero") else None
        if m:
            return {"60": 599, "65": 636}[m[1]]
    if label == "Grand California" or line == "Boxdrive":
        found = {{600: 599, 680: 684}.get(s) for s in sizes}
        return found.pop() if len(found) == 1 else None
    if name in _SIZED and make in ("", "Fiat", "Citroën", "Peugeot", "Opel"):
        found = {_DUCATO_SIZE.get(s) for s in sizes}
        if len(found) == 1:
            return found.pop()
        if found:
            return None
    if label == "Movano" and year and year >= 2022:
        label = "Ducato"
    if label == "Master" and not (year and year <= 2023):   # the next Master has other lengths
        return None
    if label in _L_LENGTH:
        for text in (head, own):
            numbers = {int(m[1]) for m in _L_ONLY.finditer(text)}
            if len(numbers) == 1:
                return _L_LENGTH[label].get(numbers.pop())
            if numbers:
                return None
        return None
    if label == "California":
        year = year or _title_year(head)
        if re.search(r"\bt6\b|\b(?:t ?)?6[.,]1\b", head) or (year and year <= 2022):
            return 490
        return 517 if re.search(r"\bt7\b", head) or (year and year >= 2025) else None
    if label in ("Nugget", "Nugget Plus") and year and year != 2023:   # 2023: both generations were sold
        numbers = {int(m[1]) for m in _L_ONLY.finditer(head)} or ({2} if label == "Nugget Plus" else set())
        sizes = {1: 497, 2: 534} if year <= 2022 else {1: 505, 2: 545}
        return sizes.get(numbers.pop()) if len(numbers) == 1 and (year <= 2022 or label == "Nugget") else None
    if label == "Marco Polo":
        return 514
    if label in ("T6.1", "T6", "Transporter") and make == "Volkswagen" and (label == "T6.1" or year and year <= 2023):
        return 530 if _LWB.search(head) else 490 if {int(m[1]) for m in _L_ONLY.finditer(head)} == {1} else None
    if label in ("Vito", "V-Klasse"):
        found = {m[1].replace("-", "").replace(" ", "") for m in _MB_SIZE.finditer(head)}
        if len(found) == 1:
            return {"extralang": 537, "xl": None, "kompakt": 489, "compact": 489, "lang": 514}[found.pop()]
    return None


def _length(raw, head, text, own, known):
    site = raw.get("length_cm")
    if isinstance(site, (int, float)) and not isinstance(site, bool) and 400 <= site <= 1200:
        return round(site), 0
    for part, in_title in ((head, True), (text, False)):
        found = _candidates(part, in_title)
        if not found:
            continue
        if max(found) - min(found) <= 5:
            return found[0], 0
        near = [n for n in found if known and abs(n - known) <= 6]
        return (near[0], 0) if near else (None, 0)   # several vehicles or a typing error: don't choose
    return (known, 1) if known else (None, 0)


def _roof(raw, head, text, label):
    site = _fold(raw.get("roof")).strip()
    if site in ("hefdak", "hoogdak", "hoogdak_hefdak", "standaard"):
        return site
    if site:
        pop, high = _says(_HEFDAK, site), _says(_HOOGDAK, site)
        if pop or high:
            return "hoogdak_hefdak" if pop and high else "hefdak" if pop else "hoogdak"
        if _LOWROOF.search(site) or site in ("standard", "normal", "laag", "normaal"):
            return "standaard"
    pop, high, low = _stated(head, text, _HEFDAK), _stated(head, text, _HOOGDAK), _stated(head, text, _LOWROOF)
    if high is None and label not in ("Crafter", "TGE"):
        heights = {int(m[2]) for m in _LH.finditer(head)} or {int(m[1]) for m in _H.finditer(head)} or {int(m[2]) for m in _LH.finditer(text)} \
            or {int(m[1] or m[2]) for m in _H_CONTEXT.finditer(text)}
        if heights and min(heights) >= 2:
            high = 1
        elif heights == {1}:
            low = 1
    if pop:
        return "hoogdak_hefdak" if high else "hefdak"
    if high:
        return "" if low else "hoogdak"
    return "standaard" if low else ""


def _number(raw_value, patterns, head, text):
    n = _small_int(raw_value)
    if n:
        if patterns is _BEDS:   # some sites count beds here, not berths: a higher 'Slaapplaatsen: 4' in the text is clearer
            stated = {int(m[1]) for m in patterns[1].finditer(text) if not m[2]}
            if len(stated) == 1 and n < max(stated) <= 6:
                return stated.pop()
        return n
    both = _BOTH.search(head) or _BOTH.search(text)
    if both:
        return _to_int(both[1])
    for part in (head, text):
        for rx in reversed(patterns):   # 'Slaapplaatsen: 4' is clearer than a loose '2 slaapplaatsen'
            values = set()
            for m in rx.finditer(part):
                if _PARTIAL.search(part[m.end():m.end() + 24]) or _EXTRA.search(part[max(0, m.start() - 16):m.start()]) \
                        or _OPTION.search(_around(part, m.start(), m.end(), 20, 30)[1]):
                    continue
                a, op, b = _to_int(m[1]), m[2], int(m[3]) if m[3] else None
                values.add(a + b if b and op == "+" else max(a, b) if b else a)
            if len(values) == 1:
                n = values.pop()
                return n if 1 <= n <= 9 else None
            if values:
                return None
    if patterns is _BEDS and (m := _SLEEP_PERSONS.search(head) or _SLEEP_PERSONS.search(text)):
        return int(m[1] or m[2])
    return None


def _to_int(word):
    return int(word) if word.isdigit() else _WORDNUM.get(word, 0)


def _gear(raw, head, text):
    site = _fold(raw.get("gear"))
    if re.search(r"auto|dsg|tronic", site):
        return "automaat"
    if re.search(r"hand|manu|schalt|schakel", site):
        return "handgeschakeld"
    for part in (head, text):
        auto, manual = _says(_AUTO, part), _says(_MANUAL, part)
        if part is head and auto is None:
            auto = _says(_AUTO_TITLE, part)
        if auto == 1 and manual != 1:
            return "automaat"
        if manual == 1 and auto != 1:
            return "handgeschakeld"
        if auto and manual:
            return ""
    return ""


def _fuel(raw, head, text):
    site = _fold(raw.get("fuel"))
    if site:
        diesel, petrol = "diesel" in site, bool(re.search(r"benzin|petrol|essence|gasoline|super", site))
        electric = bool(_ELECTRIC.search(site))
        if "hybri" in site or "phev" in site or (electric and (diesel or petrol)):
            return "hybride"
        if diesel or petrol or electric:
            return "diesel" if diesel else "benzine" if petrol else "elektrisch"
    for part in (head, text):
        if _says(_HYBRID, part) == 1:
            return "hybride"
        if _ELECTRIC_TEXT.search(part):
            return "elektrisch"
        d, p = bool(_ENGINE_D.search(part)), bool(_ENGINE_P.search(part))
        if d == p:
            d, p = _says(_DIESEL, part) == 1, _says(_PETROL, part) == 1
        if d != p:
            return "diesel" if d else "benzine"
    return ""


def _model(raw, head, conv, line, make, label):
    if conv:
        anchor = line[1] if line else None
        m = conv.brand.search(head) if not anchor else None
        end = anchor.end() if anchor else m.end() if m else None
        number = _MODEL_NO.match(head[end:end + 30]) if end is not None else None
        name = line[0] if line else ""
        if anchor and re.search(r"\d", anchor[0]) and len(anchor[0]) < 8 and not name[0].isdigit():   # 'V594', 'D55': the line is the number
            name = anchor[0].replace(" ", "").upper()
            number = None
        if number:
            digits = number[1].replace(" ", "").replace("-", "").upper()
            name = digits if name and digits.startswith(name.upper()) and not name[0].isdigit() else f"{name} {digits}".strip()
        elif name and conv.name in _SIZED and not re.search(r"\d{2}", name):
            sizes = {m[1] for m in _SIZE_NO.finditer(head)}
            if len(sizes) == 1:
                name += " " + sizes.pop()
        if name:
            return name
    elif label:
        if label == "California":
            m = re.search(r"california (ocean|coast|beach)", head)
            return f"California {m[1].title()}" if m else label
        if label == "Grand California":
            m = re.search(r"grand california (600|680)", head)
            return f"Grand California {m[1]}" if m else label
        return label
    site = " ".join(str(raw.get("model") or "").split())
    if site and len(site) <= 30 and _fold(site) not in ("andere", "overige", "overig", "sonstige", "other", "others", "overige modellen", "andere modelle"):
        return site
    return ""


_GENERIC_MAKE = _rx(r"^(?:overige?\w*|andere\w*|sonstige\w*|other\w*|onbekend|unknown|divers\w*|eigenbau|zelfbouw|-)\b|^$")


def enrich(raw):
    """Copy of a raw listing plus the facts of contract section 3."""
    title = _fold(raw.get("title"))
    head = " | ".join(x for x in (title, _fold(raw.get("version")), _fold(f"{raw.get('make') or ''} {raw.get('model') or ''}").strip()) if x)
    text, own = _clean(_fold(_unglue(raw.get("description")))[:20000])

    raw_base, raw_conv = _raw_make(raw)
    raw_base = raw_base or raw.get("chassis") or ""
    conv = _converter(raw_conv, title, _fold(raw.get("model")).strip(), head, own)
    make, label, in_head = _van(raw_base, head, own)
    kind = _camper_type(raw, title, head, own, conv, make, label, in_head)
    bus_line, other_line = _first_lines(conv, head) if conv else (None, None)
    if conv and not (bus_line or other_line) and not conv.brand.search(title) and (m := conv.brand.search(own)):
        found = _first_lines(conv, own[m.start():m.end() + 30])
        line_name = (found[0] or found[1] or ("",))[0]
    else:
        line_name = ""
    line = bus_line or other_line
    model = _model(raw, head, conv, line, make, label) or line_name

    year = raw.get("year") if isinstance(raw.get("year"), int) else None
    known = _model_length(head, own, conv, (line or (line_name,))[0], make, label, year) if kind != "other" else None
    length, estimated = _length(raw, head, text, own, known)

    everything = f"{head}\n{text}"
    toilet = 0 if _NOT_BUILT_IN["toilet"].search(everything) and _says(_PORTA, everything) != 1 else _flag(raw.get("toilet"))
    if toilet is None:
        portable = _says(_PORTA, everything)
        toilet = 1 if portable == 1 else _stated(head, text, _TOILET)
    shower, heating, solar = (_site_flag(raw.get(key), rx, lookalike, head, text) for key, rx, lookalike in (
        ("shower", _SHOWER, _OUT_SHOWER), ("heating", _HEATING, _SEAT_HEAT), ("solar", _SOLAR, None)))
    if _NOT_BUILT_IN["shower"].search(everything):
        shower = 0

    converter = conv.name if conv else ""
    brands = [b for b in (make, converter, raw_conv if raw_conv and _BY_NAME[raw_conv].brand.search(title) else "") if b]
    if not raw_base and not raw_conv and not _GENERIC_MAKE.search(_fold(raw.get("make")).strip()):
        brands.append(" ".join(str(raw["make"]).split()))
    brands = list(dict.fromkeys(brands))

    first = converter or make
    name = f"{first} {model}".strip() if first and model else ""
    if name and _fold(model).startswith(_fold(first)):
        name = model
    if not name:
        plain = " ".join(str(raw.get("title") or "").split())
        name = plain if len(plain) <= 48 else plain[:48].rsplit(" ", 1)[0]

    gear, fuel = _gear(raw, head, text), _fuel(raw, head, text)
    maybe = [] if make else facts_models.possible(raw, converter, model, gear, fuel, length)
    return dict(raw, camper_type=kind, base=make, base_maybe=maybe,
                converter=converter, brands=brands, model=model, length_cm=length, length_est=estimated,
                roof=_roof(raw, head, text, label), toilet=toilet, shower=shower, heating=heating, solar=solar,
                beds=_number(raw.get("beds"), _BEDS, head, text), seats=_number(raw.get("seats"), _SEATS, head, text),
                gear=gear, fuel=fuel, name=name)


def is_buscamper(facts):
    return facts.get("camper_type") == "bus"
