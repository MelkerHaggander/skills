"""Course script of examples/historia-revolutioner.html. Build it with: python3 tools/build_examples.py"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "study" / "scripts"))
from author import Course, Figure  # noqa: E402

WORK, OUT = sys.argv[1:3]

CHNM = "Roy Rosenzweig Center for History and New Media och American Social History Project"
EXH = "https://revolution.chnm.org/exhibits/show/liberty--equality--fraternity"
MUS = "https://www.scienceandindustrymuseum.org.uk/objects-and-stories"

c = Course(
    "historia-revolutioner", "Upplysning, revolutioner och Napoleon",
    subject="Fem historiska områden inför provet i Historia 1a1", language="sv", mode="exam", level="some_experience",
    policy="open_research", style="stepwise", detail="balanced", visual="when_helpful",
    contexts=["vardag", "arbetsliv"], education="Gymnasiet, årskurs 3",
    scope="En sammanhängande genomgång av upplysningen, amerikanska revolutionen, franska revolutionen, industriella "
          "revolutionen och Napoleon. Tyngdpunkten är orsaker, förlopp, konsekvenser och motiverade resonemang.",
    out_of_scope="Enskilda slag, längre biografier, konst och musik. Guiden tar upp fem områden, inte hela kursen "
                 "Historia 1a1.",
    prerequisites="Du har läst lite historia tidigare. Centrala begrepp förklaras här och inga årtal förutsätts.",
    resources="En webbläsare. Alla förklaringar, uppgifter och lösningar finns i filen och fungerar utan internet.",
    curriculum={
        "country": "Sverige", "course_name": "Historia 1a1, 50 poäng (HISHIS01a1)", "program": None,
        "syllabus_version": None, "source_ids": ["src_kurs"],
        "alignment_note_md":
            "Jag har jämfört innehållet med Skolverkets ämnesplan för HISHIS01a1, som gäller utbildning som påbörjats "
            "före 1 juli 2025. Guiden berör upplysningstiden, industrialiseringen, politiska förändringar och enskilda "
            "personers betydelse. Den tränar orsaker, konsekvenser och olika perspektiv. Övriga epoker, 1900-talet och "
            "arbetet med källmaterial ingår inte. Jämförelsen är min egen och inget officiellt godkännande."},
    how_to_study="""
**Ett studiepass på ungefär 1 h.** Följ ordningen nedan. Tiderna är en plan, inte ett mått på vad du kan.

| Tid i passet | Gör detta |
| --- | --- |
| 0-20 min | Läs de fem avsnitten. Besvara kontrollen efter varje avsnitt. |
| 20-35 min | Förklara de fem punkterna högt utan att läsa, ungefär tre minuter per punkt. |
| 35-48 min | Gör jämförelsen och skriv resonemanget. Jämför med lösningen och matrisen. |
| 48-53 min | Gör provet med fem minuters tidsgräns. |
| 53-60 min | Läs lösningarna. Gå tillbaka till det du missade och förklara det igen. |

**Så bygger du ett resonemang:** påstående, konkret exempel, hur eller varför det hänger ihop, konsekvens och en
begränsning. Skilj på långsiktig bakgrund och utlösande händelse, och på det som förändrades och det som bestod.

Guiden har en enda modul. Modulprovet är därför också det avslutande provet. Skrivuppgiften tränar det som provet inte
kan mäta: ditt eget resonemang.
""", work_dir=WORK)

# ---------------------------------------------------------------- sources (opened 2026-12-22)
READ = "2026-12-22"
c.source("src_upp", "The Enlightenment and Human Rights", url=f"{EXH}/enlightenment-and-human-rights/", by=CHNM,
         accessed=READ, note="Upplysningens syn på förnuft och frihet, Locke, Montesquieu, Voltaire och Rousseau samt gränserna för rättigheterna.")
c.source("src_skatt", "Parliamentary taxation of colonies, international trade, and the American Revolution, 1763-1775",
         url="https://history.state.gov/milestones/1750-1775/parliamentary-taxation",
         by="Office of the Historian, U.S. Department of State", accessed=READ, note="Skulderna efter Sjuårskriget, skatterna och protesterna till 1775.")
c.source("src_dekl", "The Declaration of Independence: What Does it Say?", by="National Archives (USA)",
         url="https://www.archives.gov/founding-docs/declaration/what-does-it-say", accessed=READ, note="Självständighetsförklaringens syfte och ord om rättigheter.")
c.source("src_konst", "The Constitution: What Does it Say?", by="National Archives (USA)",
         url="https://www.archives.gov/founding-docs/constitution/what-does-it-say", accessed=READ, note="Maktdelning och förhållandet mellan delstater och förbundsstat.")
c.source("src_konstfr", "Constitution questions and answers", by="National Archives (USA)",
         url="https://www.archives.gov/founding-docs/constitution-q-and-a", accessed=READ, note="Året 1787, tilläggen och reglerna som rörde slaveri.")
c.source("src_fra1", "Social Causes of the Revolution", url=f"{EXH}/social-causes-of-revolution/", by=CHNM,
         accessed=READ, note="De tre stånden, fattigdomen, brödet och frågan om röstning per stånd.")
c.source("src_fra2", "Monarchy Falls", url=f"{EXH}/monarchy-falls/", by=CHNM,
         accessed=READ, note="Statens skulder, generalständerna 1789 och kungens fall 1791 till 1793.")
c.source("src_fra3", "War, Terror, and Resistance to the Revolution", url=f"{EXH}/war-terror-and-resistance/", by=CHNM,
         accessed=READ, note="Kriget från 1792, skräckväldet och direktoriet.")
c.source("src_ind1", "The High Wage Economy and the Industrial Revolution: A Restatement",
         url="https://www.nuff.ox.ac.uk/Economics/History/Paper115/allen115.pdf", by="Robert C. Allen, University of Oxford",
         published="2013", locator="Abstract och inledning",
         accessed=READ, note="Tolkningen att höga löner och billig energi gjorde maskiner lönsamma, och kritiken mot den.")
c.source("src_ind2", "Richard Arkwright", url=f"{MUS}/richard-arkwright", by="Science and Industry Museum, Manchester",
         accessed=READ, note="Spinnmaskinen, fabriken i Cromford och arbetet i spinnerierna.")
c.source("src_ind3", "Manchester, cotton and slavery", url=f"{MUS}/manchester-cotton-and-slavery",
         by="Science and Industry Museum, Manchester", accessed=READ, note="Kopplingen mellan bomullsfabrikerna och slavarbetet.")
c.source("src_ind4", "The first railways", url=f"{MUS}/first-railways", by="Science and Industry Museum, Manchester",
         accessed=READ, note="Järnvägen mellan Liverpool och Manchester 1830.")
c.source("src_ind5", "1833 Factory Act", url="https://cdn.nationalarchives.gov.uk/documents/education/factory-actdoc.pdf",
         by="The National Archives (Storbritannien)", accessed=READ, note="Reglerna för barnarbete 1833 och hur de kontrollerades.")
c.source("src_nap", "The Napoleonic Experience", url=f"{EXH}/napoleonic-experience/", by=CHNM,
         accessed=READ, note="Napoleons väg till makten, inrikespolitik, krig och fall.")
c.source("src_lag", "The French Civil Code (1804)", url="https://revolution.chnm.org/d/509/", by=CHNM,
         accessed=READ, note="Civillagens likhet inför lagen för män och kvinnors underordning i äktenskapet.")
c.source("src_kurs", "Ämne - Historia (Gymnasieskola)", by="Skolverket", locator="Historia 1a1, 50 poäng: centralt innehåll",
         url="https://syllabuswebb.skolverket.se/syllabuscw/jsp/subject.htm?date=2026-10-01&subjectCode=HIS&tos=gy",
         accessed=READ, note="Kursens centrala innehåll, för jämförelsen med ämnesplanen.")

# ---------------------------------------------------------------- objectives
c.objective("o_upp", "Förklara upplysningens idéer",
            outcome="Förklarar hur upplysningens syn på förnuft och rättigheter kunde användas mot äldre maktordningar.",
            criteria=["Använder två tänkare och deras idéer korrekt.", "Visar ett samband mellan en idé och ett politiskt krav."])
c.objective("o_usa", "Förklara den amerikanska revolutionen",
            outcome="Kopplar konflikten om skatter till självständigheten och till den nya statens uppbyggnad.",
            criteria=["Skiljer orsaker, förlopp och konsekvenser åt.", "Skiljer maktdelning från federalism."])
c.objective("o_fra", "Förklara den franska revolutionen",
            outcome="Förklarar hur ekonomiska, sociala och politiska problem förstärkte varandra och hur styret förändrades.",
            criteria=["Binder ihop minst två orsaker.", "Skiljer revolutionens ideal från utfallet."])
c.objective("o_ind", "Förklara industrialiseringen",
            outcome="Kopplar Storbritanniens förutsättningar till ny produktion och till olika följder för olika grupper.",
            criteria=["Visar hur två förutsättningar förstärkte varandra.", "Jämför följderna för minst två grupper."])
c.objective("o_nap", "Bedöm Napoleons betydelse",
            outcome="Argumenterar för Napoleons betydelse med belägg och en invändning.",
            criteria=["Använder ett belägg och en invändning.", "Skiljer stor påverkan från god påverkan."])

m = c.module("Från upplysningens idéer till ett förändrat Europa",
             summary="Fem förändringar som hänger ihop: idéer om rättigheter, två politiska revolutioner, en ny sorts "
                     "produktion och Napoleons Europa.",
             objectives=["o_upp", "o_usa", "o_fra", "o_ind", "o_nap"])

# ---------------------------------------------------------------- 1
s1 = m.section("Upplysningen: förnuft och rättigheter", objectives=["o_upp"], sources="src_upp", body="""
Upplysningen var en idérörelse som växte fram i Europa under 1700-talet. Den tog metoden från naturvetenskapen och
använde den på samhället: undersök verkligheten och pröva med förnuftet, i stället för att lita på tradition.

**1. Utgångspunkten.** Kungar motiverade ofta sin makt med att den kom från Gud. Upplysningens författare frågade i
stället vilket styre som går att försvara med förnuftiga skäl. Frihet betydde för dem bland annat religionsfrihet,
tryckfrihet och skydd mot godtycklig makt.

**2. Fyra tänkare, fyra svar.**

| Tänkare | Huvudidé | Vad den utmanade |
| --- | --- | --- |
| John Locke, sent 1600-tal | Människor har **naturliga rättigheter**. Styret vilar på **samtycke**. | Kungens makt av Guds nåde |
| Montesquieu, *Om lagarnas anda* 1748 | **Maktdelning:** ingen får för mycket makt. | Enväldet |
| Voltaire | Människor får tro olika och säga vad de tycker. | Kyrkans makt och censuren |
| Rousseau, *Om samhällsfördraget* 1762 | **Samhällsfördrag:** styret bygger på ett avtal. Folket bestämmer. | Makt genom arv |

**3. Från idé till politik.** Franska kungamakten och kyrkan försökte stoppa böckerna, men idéerna spreds ända in bland
kungens egna ministrar. När konflikter om skatt och makt bröt ut gav idéerna ett språk för kraven: rättigheter,
samtycke och delad makt.

**4. Gränserna.** Författarna talade ofta om rättigheter i allmänhet. Om fattiga, kvinnor, judar och förslavade skulle ha
samma rättigheter lämnades öppet. Rousseau sade dessutom lite om hur den enskilde skyddas mot folkets beslut.

Idéerna räcker inte som ensam orsak till revolutionerna. De gjorde det möjligt att kräva ett annat styre när krisen
väl kom.
""", examples=["""
**Vardagsexempel: föreningen.** Ordföranden i en idrottsförening höjer avgiften utan att fråga medlemmarna. "Så har vi
alltid gjort", säger ordföranden.

- *Tradition* är alltså det enda skälet. Upplysningens första fråga är om det finns ett bättre.
- *Samtycke* saknas. Medlemmarna har inte fått säga ja eller nej.
- *Slutsats:* striden om en avgift blir en strid om vem som får bestämma.

Samma tankesteg togs mot kungar. Likheten har en gräns: en medlem kan lämna föreningen, en undersåte kunde sällan lämna
sitt land.
"""], mistakes=["Att tro att alla upplysningstänkare ville ha samma styre. De var eniga om förnuftet men inte om makten: "
                "Montesquieu ville dela upp den, Rousseau ville lägga den hos folket."])
s1.choice("En minister skriver lagarna, dömer i domstolen och leder polisen. Vilken idé är den mest direkta kritiken?",
          right="Montesquieus idé om delad makt",
          wrong=["Voltaires idé om religiös tolerans", "Lockes idé om naturliga rättigheter", "Rousseaus idé om folkets beslut"],
          solution="Problemet är att samma person har all makt. Det är just det som Montesquieu ville förhindra. Voltaires "
                   "tolerans handlar om tro och yttrande. Locke och Rousseau handlar om varifrån makten kommer, inte om hur "
                   "den delas upp.")

# ---------------------------------------------------------------- 2
s2 = m.section("Amerikanska revolutionen: från skatt till ny stat", objectives=["o_usa"],
               sources=["src_skatt", "src_dekl", "src_konst", "src_konstfr"], body="""
De tretton kolonierna i Nordamerika bröt sig loss från Storbritannien och byggde en ny sorts stat. Kedjan börjar med
skulder efter ett krig.

**1. Bakgrunden.** Sjuårskriget slutade **1763**. Storbritannien hade vunnit men var djupt skuldsatt. Parlamentet ville få in
mer pengar från kolonierna och började kontrollera tullarna hårdare.

**2. Konflikten trappas upp.** Stämpelskatten **1765** lade en avgift på papper och juridiska handlingar. Kolonisterna saknade
egna ledamöter i parlamentet och ansåg därför att det inte fick beskatta dem. Skatten togs bort, men nya kom 1767. I
december 1773 kastade kolonister te i Bostons hamn. Storbritannien svarade med att stänga hamnen.

**3. Krig och självständighet.** I april 1775 drabbade trupperna samman vid Lexington och Concord. I juli **1776** kom
självständighetsförklaringen. Den motiverar brytningen med att människor har rättigheter som ingen kan ta ifrån dem. Där
syns upplysningens språk. Freden slöts 1783.

**4. En ny stat.** Konstitutionen skrevs **1787**. Den delar makten på två sätt:

| Princip | Betyder | Exempel |
| --- | --- | --- |
| **Maktdelning** | Tre grenar av staten kontrollerar varandra. | Kongressen, presidenten och Högsta domstolen |
| **Federalism** | Makten delas mellan delstater och förbundsstat. | Delstater stiftar egna lagar, men federal lag väger tyngst. |

De tio första tilläggen, *Bill of Rights*, skyddar bland annat yttrandefrihet och religionsfrihet.

**5. Gränserna.** Förklaringen sade att alla människor är skapade lika. Ändå fanns slaveriet kvar, och konstitutionen
innehöll regler om det. Styret förändrades mer än samhället.
""", examples=["""
**Orsak, förlopp och konsekvens för stämpelskatten.**

- *Orsak:* Storbritanniens skulder efter kriget.
- *Förlopp:* protester, upplopp och bojkott av brittiska varor. Skatten togs bort.
- *Konsekvens:* de tretton kolonierna fick en gemensam sak att samlas kring.

Det sista ledet är det viktiga. Skatten fick stor betydelse för att den förde kolonierna samman, inte för pengarna den gav.
"""], mistakes=["Att skriva att kolonisterna gjorde uppror för att skatterna var höga. Tullen på socker sänktes till och med. "
                "Striden gällde vem som hade rätt att besluta om skatt."])
s2.choice("Presidenten vill höja en skatt. Kongressen säger nej, och skatten höjs inte. Vilken princip visar det?",
          right="Maktdelning", wrong=["Federalism", "Samhällsfördrag", "Självständighet"],
          solution="Två grenar av samma stat kontrollerar varandra. Det är maktdelning. Federalism hade gällt en gräns mellan "
                   "en delstat och förbundsstaten. Samhällsfördrag är idén om varför ett styre är legitimt. Självständighet "
                   "är brytningen med Storbritannien.")

# ---------------------------------------------------------------- 3
s3 = m.section("Franska revolutionen: kris, ideal och våld", objectives=["o_fra"], sources=["src_fra1", "src_fra2", "src_fra3"],
               body="""
Franska revolutionen började som ett försök att rädda statens ekonomi. Tio år senare var kungen död och en general hade
tagit makten.

**1. Orsaker som förstärkte varandra.**

| Typ | Problemet | Varför det blev farligt |
| --- | --- | --- |
| Ekonomi | Staten hade stora skulder efter krigen. Brödet var dyrt 1789. | Kungen behövde nya skatter när många redan levde på gränsen. |
| Samhälle | Präster och adel hade privilegier genom sin börd. | Det tredje ståndet var den stora majoriteten men stod utanför. |
| Politik | I generalständerna hade varje stånd en röst. | De två första stånden kunde tillsammans rösta ned det tredje. |
| Idéer | Upplysningen krävde likhet och frihet. | Missnöjet fick ett gemensamt språk. |

**2. 1789, genombrottet.** Generalständerna möttes i maj. Den 17 juni förklarade det tredje ståndet att det ensamt
företrädde nationen. Den **14 juli** stormades Bastiljen. I augusti avskaffades privilegierna, och rättighetsförklaringen
antogs.

**3. 1791 och 1792, kungen faller.** I juni 1791 försökte kungen fly och greps. Våren 1792 gick Frankrike i krig, och
fienden trängde in i landet. Rädslan för förräderi växte. I augusti **1792** avsattes kungen, och Frankrike blev republik. Han
avrättades i januari 1793.

**4. 1793 och 1794, skräckväldet.** Landet var i krig både utåt och inåt. Välfärdsutskottet styrde med tvång, och en
revolutionsdomstol dömde misstänkta fiender till döden. Robespierre störtades i juli 1794.

**5. Utfallet.** Privilegierna var borta. Men rättigheterna gällde inte kvinnor på samma sätt som män, och direktoriet som
styrde från 1795 blev aldrig stabilt. 1799 tog Napoleon makten.
""", examples=["""
**En kedja i stället för en lista.**

1. Staten hade skulder och behövde nya skatter.
2. *Därför* kallade kungen in generalständerna.
3. *Där* uppstod striden om hur man skulle rösta.
4. *Då* bröt sig det tredje ståndet ur.

Så blev en budgetkris en fråga om vem som har makten. Varje led förklarar nästa. En lista med tre orsaker visar inte det.
"""], mistakes=["Att tro att stormningen av Bastiljen avsatte kungen. Ludvig XVI var kvar som kung i tre år till och "
                "avsattes först i augusti 1792."])
s3.choice("Varför blev revolutionen mer radikal under 1792?",
          right="Kriget ökade misstron mot kungen", wrong=["Napoleon tog makten i Paris", "Generalständerna kallades in",
                                                         "Privilegierna infördes på nytt"],
          solution="Motgångarna i kriget gjorde att många såg kungen som en förrädare, och i augusti avsattes han. Napoleon tog "
                   "makten först 1799. Generalständerna möttes redan 1789. Privilegierna avskaffades 1789 och infördes inte "
                   "på nytt 1792.")

# ---------------------------------------------------------------- 4
s4 = m.section("Industriella revolutionen: från hem till fabrik", objectives=["o_ind"],
               sources=["src_ind1", "src_ind2", "src_ind3", "src_ind4", "src_ind5"], body="""
Den industriella revolutionen är ingen enskild händelse. Det är en lång förändring av hur varor tillverkades. Den började
i Storbritannien under 1700-talets andra hälft.

**1. Varför Storbritannien?** Flera förutsättningar samverkade.

- **Energi och löner.** Kolet var billigt och lönerna höga. Då lönade det sig att låta maskiner ersätta arbete. Så förklarar
  ekonomhistorikern Robert Allen saken. Andra forskare menar tvärtom att fabrikerna byggde på kvinnors och barns låga löner.
- **Efterfrågan.** Bomullstyg var populärt i Storbritannien och en viktig handelsvara i andra delar av världen.
- **Kolonier och slavarbete.** Den mesta bomullen som spanns i Manchester på 1780-talet odlades av förslavade människor.

**2. Vad som ändrades.** Garn hade spunnits för hand i hemmen. Richard Arkwright fick patent på en spinnmaskin **1769** och
byggde en fabrik där vattenhjul drev maskinerna. Senare kom ångmaskinen. Den behövde kol men ingen fors, så fabrikerna
kunde ligga i städerna. 1830 öppnade järnvägen mellan Liverpool och Manchester.

**3. Följderna såg olika ut.**

| Grupp | Ganska snart | Under 1800-talet |
| --- | --- | --- |
| Fabriksägare | Stora vinster | Växande ekonomisk makt |
| Arbetare | Upp till 13 timmar långa skift, buller, damm och trånga städer | Regler för arbetstid, fackföreningar och på sikt högre levnadsstandard |
| Förslavade i Amerika | Hårdare press när fabrikerna ville ha mer bomull | Slaveriet avskaffades land för land |

**4. Staten reagerar.** En brittisk lag från **1833** förbjöd fabriksarbete för barn under nio år, begränsade arbetstiden för
äldre barn och tillsatte fyra inspektörer. Kontrollen var svag i början.
""", examples=["""
**Arbetslivsexempel: bageriet.** Ett bageri köper en stor ugn. Ugnen lönar sig för att elen är billig. Den gör att bageriet
kan sälja till fler butiker, och vinsten betalar en ugn till. Varje del gör nästa möjlig.

Så fungerade det också med kol och ånga:

- Billigt kol gjorde det lönsamt att använda ångmaskiner.
- Ångmaskiner kunde pumpa vatten ur gruvorna, så att mer kol gick att bryta.
- Mer kol gav energi till fler fabriker och till järnvägen.

Visa alltid *hur* den ena faktorn påverkar den andra. Att båda fanns i samma land är ingen förklaring.
"""], mistakes=["Att tro att ångmaskinen startade allt. De första stora spinnerierna drevs av vatten. Ångan gjorde att "
                "fabrikerna kunde bli fler och flytta in till städerna."])
s4.choice("En fabrikör vill öppna ett spinneri i en stad utan forsande vatten. Vad gör det möjligt?",
          right="En ångmaskin som eldas med kol", wrong=["Arkwrights första fabrik i Cromford", "En lag om kortare arbetstid",
                                                         "Garn som spinns för hand hemma"],
          solution="Ångmaskinen är inte bunden till en fors, bara till bränsle. Fabriken i Cromford drevs av vattenhjul. En lag "
                   "om arbetstid ger ingen drivkraft. Handspinning i hemmen är just det som fabriken ersätter.")

# ---------------------------------------------------------------- 5
fig = Figure(780, 330, "Fem förändringar på en tidslinje",
             "Tidslinje från 1750 till 1820. Upplysningen pågår från före 1750 till omkring 1790. Den amerikanska revolutionen "
             "pågår 1763 till 1787, den franska 1789 till 1799 och Napoleons tid 1799 till 1815. Den industriella "
             "revolutionen börjar på 1760-talet och fortsätter efter 1820.")
X = lambda year: 40 + (year - 1750) * 10
for y in range(1750, 1821, 10):
    fig.line(X(y), 40, X(y), 296, color="gray", width=1, dashed=True)
    fig.text(X(y), 28, str(y), size=14, anchor="middle")
fig.box(X(1750), 52, 400, 38, "Upplysningen", color="blue")
fig.box(X(1763), 100, 240, 38, "Amerikanska revolutionen", color="orange")
fig.box(X(1789), 148, 100, 38, "Franska", color="red", bold=False)
fig.box(X(1799), 196, 160, 38, "Napoleon", color="green")
fig.box(X(1765), 244, 550, 38, "Industriella revolutionen", color="gray")
fig.arrow(X(1820), 263, X(1820) + 32, 263)
fig.text(40, 318, "Pilen visar att industrialiseringen fortsätter efter 1820.", size=14)
c.figure("fig_tid", fig, alt="Tidslinje 1750 till 1820 med fem staplar. Upplysningen kommer först, de politiska revolutionerna "
         "följer på varandra och industrialiseringen löper samtidigt och fortsätter.",
         caption="Tre av förändringarna följer på varandra. Industrialiseringen pågår samtidigt.",
         sources=["src_upp", "src_skatt", "src_konstfr", "src_fra2", "src_nap", "src_ind2"])

s5 = m.section("Napoleon: reformer och erövringar", objectives=["o_nap"], sources=["src_nap", "src_lag"], figures=["fig_tid"], body="""
Napoleon Bonaparte tog över ett land i revolution och gjorde det till ett kejsardöme. Avslutade han revolutionen eller
spred han den? Det finns belägg för båda.

**1. Vägen till makten.** Han blev känd som general i Italien 1796. **1799** tog han makten i en statskupp. 1802 blev han konsul
på livstid, och **1804** krönte han sig till kejsare.

**2. Vad han behöll och vad han bröt med.**

| Behöll från revolutionen | Bröt med revolutionen |
| --- | --- |
| Män blev lika inför lagen i civillagen 1804. | Hustrun blev skyldig att lyda sin man. |
| Skicklighet gick före börd. | En ny adel växte fram bland dem som tjänade staten. |
| De feodala privilegierna förblev avskaffade. | Tidningar stängdes, och valen förlorade sin betydelse. |
| Protestanter och judar fick utöva sin tro. | En här skickades för att återinföra slaveriet i Saint-Domingue. |

**3. Erövringarna.** Mellan 1806 och 1810 stod han på höjden av sin makt. Han ritade om kartan i de tyska staterna och satte
släktingar på troner i flera länder. Reformer följde med arméerna, men det gjorde också krig och utländskt styre.

**4. Fallet.** Handelsblockaden mot Storbritannien från 1806 misslyckades. I Spanien fastnade hären i ett långt gerillakrig
från 1808. 1812 gick han in i Ryssland med 500 000 man och förlorade det mesta av hären. Han tvingades bort 1814,
återvände och besegrades slutligt vid Waterloo **1815**.

**5. Betydelsen.** Stor påverkan är inte samma sak som god påverkan. Säg alltid vem som påverkades, och på vilket sätt.

Tidslinjen visar hur de fem områdena ligger i förhållande till varandra.
""", examples=["""
**Ett argument med invändning.**

- *Påstående:* Napoleon fick stor betydelse för att delar av revolutionen överlevde.
- *Belägg:* civillagen ersatte hundratals lokala lagar med en lag för hela landet.
- *Invändning:* samma lag gjorde hustrun underordnad sin man.
- *Slutsats:* han bevarade likheten inför lagen för män, men inte för alla.

Slutsatsen håller för att den säger vem den gäller.
"""], mistakes=["Att blanda ihop betydelse med beundran. Du kan visa att en person förändrade mycket utan att tycka att "
                "följderna var bra."])
s5.choice("I ett erövrat land blir alla män lika inför domstolen. Samtidigt höjs skatterna till kriget, och Napoleons bror "
          "blir kung. Vad visar exemplet?",
          right="Reform och utländskt styre kunde komma samtidigt",
          wrong=["Reformerna gjorde det erövrade landet självständigt", "Erövringen gav bara fördelar för befolkningen",
                 "Lika rättigheter krävde alltid att en bror blev kung"],
          solution="Exemplet har både en förbättring och ett förtryck. Därför räcker inget enkelt omdöme. Landet blev inte "
                   "självständigt, för Napoleons bror styrde det. Skatterna visar att erövringen inte bara gav fördelar. Att "
                   "de två sakerna hände samtidigt betyder inte att den ena krävde den andra.")

# ---------------------------------------------------------------- teach-back
m.teach_back("Förklara hur upplysningens idéer kunde användas mot en enväldig kung. Ta med två tänkare.", sections=s1)
m.teach_back("Förklara vägen från Sjuårskriget till konstitutionen, och skillnaden mellan maktdelning och federalism.", sections=s2)
m.teach_back("Förklara hur en budgetkris i Frankrike kunde leda till att kungen avsattes.", sections=s3)
m.teach_back("Förklara varför industrialiseringen började i Storbritannien. Jämför följderna för ägare och arbetare.", sections=s4)
m.teach_back("Förklara varför Napoleon kan beskrivas både som revolutionens arvtagare och som dess motsats.", sections=s5)

# ---------------------------------------------------------------- exercises
m.choice("Vilken jämförelse mellan den amerikanska och den franska revolutionen håller bäst?",
         right="Båda började med skatter, men bara i Frankrike avsattes det egna landets kung.",
         wrong=["Båda började med hungersnöd, men bara i Amerika ledde den till ett krig.",
                "Båda avskaffade slaveriet, men bara i Frankrike skrevs det in i en lag.",
                "Båda gav en stabil republik, men bara i Amerika antogs rättigheter."],
         objectives=["o_usa", "o_fra"], sections=[s2, s3],
         hint="Pröva varje påstående i två steg. Stämmer det som sägs om båda länderna? Stämmer skillnaden?",
         solution="I båda länderna utlöste statens skulder en strid om skatter och om vem som får besluta. Amerikanerna lämnade "
                  "den brittiska kungens rike. Fransmännen avsatte sin egen kung.\n\nDe andra faller på en del var. Kolonierna "
                  "gjorde inte uppror på grund av hunger, och båda revolutionerna ledde till krig. Slaveriet fanns kvar i USA. "
                  "Den franska republiken blev inte stabil, och Frankrike antog en rättighetsförklaring redan 1789.")
m.open("Vilken av de fem förändringarna påverkade människors arbete eller vardag mest fram till omkring 1850? Välj en och "
       "argumentera. Skriv 120 till 180 ord. Ta med ett konkret belägg, förklara hur det påverkade människor och bemöt en "
       "invändning.",
       objectives=["o_upp", "o_ind", "o_nap"], sections=[s1, s4, s5],
       hint="Börja med vem som påverkades och hur en vanlig dag förändrades. Fråga sedan vad en kritiker skulle svara.",
       solution="*Ett möjligt svar som uppfyller uppgiften:*\n\nDen industriella revolutionen påverkade vardagen mest. När garnet "
                "började spinnas i fabriker flyttade arbetet från hemmet till en plats där maskinerna bestämde takten. Tidigare "
                "kunde en familj själv fördela arbetet över dagen. I de första spinnerierna gick skift på upp till 13 timmar, "
                "även för barn. Förändringen nådde alltså rakt in i familjen: när man åt och sov, och var man bodde, eftersom "
                "fabrikerna drog folk till städerna.\n\nEn invändning är att de politiska revolutionerna gav nya rättigheter, och "
                "att det är viktigare. Det stämmer att privilegierna försvann i Frankrike. Men rättigheterna gällde inte alla, "
                "och för en person utan egendom var dagen ofta lika lång som förut. Industrialiseringen märktes däremot varje "
                "dag. Samtidigt nådde den inte alla. På landsbygden i stora delar av Europa levde många kvar som tidigare. Min "
                "slutsats gäller därför främst Storbritannien.\n\nTypiskt fel: att räkna upp uppfinningar utan att visa hur de "
                "förändrade någons dag. Läs i så fall om följderna i avsnittet om industrialiseringen.",
       rubric=[("Belägg och samband", "Räknar upp fakta eller åsikter utan att visa hur de hänger ihop med vardagen.",
                "Använder ett konkret belägg och förklarar steg för steg hur det påverkade en grupp människor.",
                "Jämför dessutom hur två grupper påverkades på olika sätt."),
               ("Invändning", "Saknar en invändning, eller nämner en utan att svara på den.",
                "Tar upp en rimlig invändning och bemöter den med ett skäl.",
                "Visar också när invändningen skulle väga tyngre."),
               ("Avgränsning", "Påstår att förändringen gällde alla, överallt.",
                "Säger tydligt vem, var eller vilken tid slutsatsen gäller.",
                "Förklarar varför gränsen går just där.")])

# ---------------------------------------------------------------- exam
e = m.exam("Fem frågor om orsaker, samband och betydelse", minutes=5)
e.choice("En påhittad text från 1770 säger: *Kungen får styra bara så länge folket har gått med på det.* Vilken idé bygger den på?",
         right="Styret vilar på samtycke", wrong=["Makten kommer från Gud", "Makten delas i tre", "Alla får tro olika"],
         objectives=["o_upp"], sections=s1,
         solution="Texten gör folkets godkännande till villkoret för makten. Det är Lockes tanke om samtycke. Att makten kommer "
                  "från Gud är den syn som texten kritiserar. Delad makt är Montesquieus idé, och rätten att tro olika drev "
                  "Voltaire.")
e.choice("Vilken kedja har orsak och följd i rätt ordning?",
         right="Krigsskulder, nya skatter, protester, självständighet",
         wrong=["Nya skatter, krigsskulder, självständighet, protester", "Protester, självständighet, krigsskulder, nya skatter",
                "Självständighet, nya skatter, protester, krigsskulder"],
         objectives=["o_usa"], sections=s2,
         solution="Skulderna från Sjuårskriget ledde till nya skatter. Skatterna ledde till protester, och konflikten slutade i "
                  "självständighet. De andra kedjorna sätter en följd före sin orsak. Skulderna kom till exempel före skatterna, "
                  "inte efter.")
e.choice("Tre stånd röstar om en skatt på adelns jord. Varje stånd har en röst. Adel och präster säger nej, det tredje "
         "ståndet säger ja. Vad händer?",
         right="Förslaget faller trots att majoriteten av folket är för",
         wrong=["Förslaget går igenom eftersom det tredje ståndet är störst", "Förslaget går igenom eftersom skatten bara gäller adeln",
                "Omröstningen blir oavgjord och kungen får avgöra"],
         objectives=["o_fra"], sections=s3,
         solution="Rösterna räknas per stånd, så resultatet blir två mot ett. Det tredje ståndets storlek spelar ingen roll, och det "
                  "gör inte heller vem som drabbas av skatten. Två mot ett är inte oavgjort. Just detta gjorde röstningen till en "
                  "strid om makt 1789.")
e.choice("Vilken förklaring visar hur två faktorer *förstärkte varandra*?",
         right="Fabriker drog folk till städerna, och folket köpte fabrikernas varor.",
         wrong=["Storbritannien hade kol, och landet hade också kolonier och hamnar.",
                "Arkwright fick patent 1769, och järnvägen öppnade sedan år 1830.",
                "Fabrikerna låg i städerna, för det var i städerna fabrikerna låg."],
         objectives=["o_ind"], sections=s4,
         solution="I det rätta svaret påverkar den ena faktorn den andra och får något tillbaka. Kol och kolonier radas bara upp "
                  "bredvid varandra. Årtalen visar ordning men inget samband. Det sista påståendet förklarar en sak med sig själv.")
e.choice("Vilket argument om Napoleon är bäst underbyggt?",
         right="Han fick stor betydelse: landet fick en gemensam lag, men valen tömdes på innehåll.",
         wrong=["Han fick stor betydelse: han var modig, begåvad och beundrad av sina soldater.",
                "Han saknade betydelse: han förlorade till slut och dog långt från Europa.",
                "Han fick god betydelse: allt som han införde följde revolutionens ideal."],
         objectives=["o_nap"], sections=s5,
         solution="Det bästa argumentet har ett belägg för påverkan och väger in en baksida. Mod och beundran säger inget om vad som "
                  "förändrades. Att han förlorade till slut betyder inte att han saknade betydelse. Att allt följde "
                  "revolutionens ideal stämmer inte: tidningar stängdes och hustrur underordnades sina män.")

# ---------------------------------------------------------------- limitations
c.limitation("Guiden är en avgränsad provförberedelse. Lärarens provfrågor och bedömning är inte kända här.")
c.limitation("Flervalsfrågorna visar inte hela din förmåga. Skriftliga och muntliga resonemang behöver bedömas av någon.")
c.limitation("Allmänt känd bakgrund, till exempel freden 1783, ångpumpar i gruvor och fackföreningar, bygger på allmän kunskap "
             "och inte på en öppnad källa.")
c.limitation("Varför industrialiseringen började i Storbritannien är omdiskuterat. Guiden nämner två tolkningar, inte alla.")

sys.exit(not c.build(f"{OUT}/historia-revolutioner.html"))
