/* Robotix MultiCharge native Home Assistant card: one backend, six honest views. */
// Isolate classic-script and module registrations across loaded releases.
(function(){
const MC_FRONTEND_VERSION=__MC_MANIFEST_VERSION__;
const MC_ELEMENT_SUFFIX="-v"+MC_FRONTEND_VERSION.replace(/\./g,"-");
const MC_CARD_TAG="robotix-multicharge-card"+MC_ELEMENT_SUFFIX;
const MC_PANEL_TAG="robotix-multicharge-panel"+MC_ELEMENT_SUFFIX;
let mcLanguage="en";
const MC_TEXT={"nl":{"Overview":"Overzicht","Charging Plan":"Laadplan","Chargeable Assets":"Voertuigen","Chargers":"Laadpalen","Settings":"Instellingen","Charging plan":"Laadplan","Charging overview":"Laadoverzicht","Refresh":"Vernieuwen","Today":"Vandaag","Tomorrow":"Morgen","All chargers":"Alle laadpalen","Show labels":"Toon","Color by":"Kleur per","Indicative forecasting":"Prognose","Vehicle":"Voertuig","Charger":"Laadpaal","Vehicle + Charger":"Voertuig + laadpaal","Show (not reserved)":"Tonen","Hide":"Verbergen","Proposed":"Voorgesteld","Accepted":"Bevestigd","Measured":"Gemeten","Indicative":"Indicatief","No vehicle selected":"Geen voertuig","Connected":"Aangesloten","Disconnected":"Niet aangesloten","Connection unknown":"Aansluiting onbekend","Vehicle unknown":"Voertuig onbekend","Unavailable":"Niet beschikbaar","Unknown":"Onbekend","Not set":"Niet ingesteld","Not assigned":"Niet toegewezen","Plan color":"Plankleur","Plan labels":"Planlabels","Active chargers":"Actieve laadpalen","Actual power":"Werkelijk vermogen","Current price":"Huidig tarief","Charging strategy":"Laadmodus","Charging site":"Laadlocatie","Solar production":"Zonneproductie","Home consumption":"Woningverbruik","Grid power":"Netvermogen","Solar surplus":"Zonne-overschot","Future tariff intervals":"Toekomstige tariefintervallen","Current import price":"Huidig aankoopttarief","Current export price":"Huidige injectievergoeding","Solar intervals":"Zonintervallen","Available surplus":"Beschikbaar overschot","Solar source":"Zonnebron","Grid direction":"Netrichting","Sources & bindings":"Bronnen","Safety & limits":"Veiligheid en limieten","Integrations":"Integraties","Readiness":"Gereedheid","Battery":"Batterij","Target":"Doel","Ready By":"Klaar om","Priority":"Prioriteit","Duration":"Duur","Requested energy":"Gevraagde energie","Charging intention":"Laadbehoefte","Charging priority":"Prioriteit","Connection":"Aansluiting","Selected vehicle":"Gekozen voertuig","Assigned asset":"Gekozen voertuig","Actual current":"Gemeten stroom","Power":"Vermogen","Source state":"Bronstatus","Status":"Status","Start charging":"Start laden","Stop charging":"Stop laden","Details":"Details","Hide details":"Sluiten","Edit":"Wijzigen","Saved":"Opgeslagen","Pending":"In behandeling","Rejected":"Geweigerd","Next planned session":"Volgende laadsessie","Next action":"Volgende stap","No active qualified vehicle plan":"Geen actieve planning","No qualified slots for this day.":"Geen laadmomenten","No vehicles":"Geen voertuigen","No charging points":"Geen laadpalen","Loading":"Laden","Error":"Fout","No data":"Geen gegevens","No connection":"Niet aangesloten","Not ready":"Niet gereed","Waiting":"Wachten","Forecast":"Prognose","If connected now":"Bij nu aansluiten","Expected":"Verwacht","Not reserved":"Niet gereserveerd","Measured power unavailable":"Geen meetgegevens","Vehicle plan":"Voertuigplan","Charger plan":"Laadpaalplan","No forecast":"Geen prognose","No vehicle":"Geen voertuig","Tariff":"Tarief","Proposed · pale color":"Voorgesteld","Accepted · solid color":"Geaccepteerd","Measured · physical source":"Gemeten","Indicative · dashed outline":"Indicatief","Add asset":"Voertuig toevoegen","Add charger":"Laadpaal toevoegen","Charging mode":"Laadmodus","Mode":"Modus","Plan":"Plan","Home Assistant":"Home Assistant","blue":"Blauw","orange":"Oranje","green":"Groen","purple":"Paars","gold":"Goud","teal":"Blauwgroen","pink":"Roze","indigo":"Indigo","olive":"Olijfgroen","brown":"Bruin","coral":"Koraal","slate":"Leigrijs","violet":"Violet","lime":"Limoen","salmon":"Zalm","cyan":"Cyaan","wine":"Wijnrood","forest":"Bosgroen","peach":"Perzik","lavender":"Lavendel","turquoise":"Turkoois","rust":"Roest","navy":"Marineblauw","moss":"Mosgroen","Guest expired":"Gast verlopen","Ready":"Gereed","No tariff":"Geen tarief","No solar":"Geen zon","No deadline":"Geen eindtijd","No charging goal":"Geen laaddoel","Limited power":"Beperkt vermogen","No source":"Geen bron","No capacity":"Geen capaciteit","Wiring unknown":"Aansluiting onbekend","Guest":"Gast","Charged":"Geladen","Charging":"Laden","Stopped":"Gestopt","Confirmed":"Bevestigd","No action":"Geen actie","Reason":"Reden","Energy":"Energie","Repeat":"Herhalen","Measured session energy":"Sessie-energie","Last confirmed session":"Laatste sessie","Measured energy":"Gemeten energie","Verified cost":"Kosten","Current range":"Stroomsterkte","Measured confirmation":"Gemeten om","Control type":"Sturing","On/off":"Aan/uit","Variable current":"Variabele stroom","Unverified":"Onbekend","No charger assigned":"Geen laadpaal","Target battery %":"Doelbatterij %","Asset name":"Voertuignaam","Asset type":"Soort","Temporary guest":"Tijdelijke gast","Guest until":"Gast tot","Expected connection":"Verwachte aansluiting","Save charging site":"Laadlocatie opslaan","Save sources":"Bronnen opslaan","Maximum group kW":"Max. vermogen kW","Group power ceiling kW":"Max. vermogen kW","Site name":"Locatienaam","Parallel chargers":"Gelijktijdige laders","Save electrical limits":"Limieten opslaan","Electrical limits":"Limieten","Battery data":"Batterijbron","Rated power":"Nominaal vermogen","Phases":"Fasen","Active session":"Actieve sessie","Add a chargeable asset":"Voertuig toevoegen","Create asset":"Toevoegen","Cancel adding":"Annuleren","Remove":"Verwijderen","Effective charging power":"Effectief laadvermogen","Car":"Auto","Bicycle":"Fiets","Motorcycle":"Motorfiets","Scooter":"Scooter","Other":"Overig","No active plan":"Geen actieve planning","Confirm connected vehicle":"Bevestig aangesloten voertuig","Connected vehicle":"Aangesloten voertuig","Not confirmed":"Niet bevestigd"},"fr":{"Overview":"Vue d’ensemble","Charging Plan":"Plan de charge","Chargeable Assets":"Véhicules","Chargers":"Bornes","Settings":"Réglages","Charging plan":"Plan de charge","Charging overview":"Vue des charges","Refresh":"Actualiser","Today":"Aujourd’hui","Tomorrow":"Demain","All chargers":"Toutes les bornes","Show labels":"Afficher","Color by":"Couleur par","Indicative forecasting":"Prévision","Vehicle":"Véhicule","Charger":"Borne","Vehicle + Charger":"Véhicule + borne","Show (not reserved)":"Afficher","Hide":"Masquer","Proposed":"Proposé","Accepted":"Confirmé","Measured":"Mesuré","Indicative":"Indicatif","No vehicle selected":"Aucun véhicule","Connected":"Connecté","Disconnected":"Déconnecté","Connection unknown":"Connexion inconnue","Vehicle unknown":"Véhicule inconnu","Unavailable":"Indisponible","Unknown":"Inconnu","Not set":"Non défini","Not assigned":"Non attribué","Plan color":"Couleur du plan","Plan labels":"Libellés du plan","Active chargers":"Bornes actives","Actual power":"Puissance réelle","Current price":"Tarif actuel","Charging strategy":"Mode de charge","Charging site":"Site de recharge","Solar production":"Production solaire","Home consumption":"Consommation du logement","Grid power":"Puissance du réseau","Solar surplus":"Surplus solaire","Future tariff intervals":"Intervalles futurs de prix","Current import price":"Prix d'achat actuel","Current export price":"Prix de vente actuel","Solar intervals":"Intervalles solaires","Available surplus":"Surplus disponible","Solar source":"Source solaire","Grid direction":"Sens du réseau","Sources & bindings":"Sources","Safety & limits":"Sécurité et limites","Integrations":"Intégrations","Readiness":"Disponibilité","Battery":"Batterie","Target":"Cible","Ready By":"Prêt pour","Priority":"Priorité","Duration":"Durée","Requested energy":"Énergie demandée","Charging intention":"Besoin de charge","Charging priority":"Priorité","Connection":"Connexion","Selected vehicle":"Véhicule choisi","Assigned asset":"Véhicule choisi","Actual current":"Courant réel","Power":"Puissance","Source state":"État de la source","Status":"État","Start charging":"Démarrer","Stop charging":"Arrêter","Details":"Détails","Hide details":"Fermer","Edit":"Modifier","Saved":"Enregistré","Pending":"En attente","Rejected":"Refusé","Next planned session":"Prochaine charge","Next action":"Prochaine étape","No active qualified vehicle plan":"Aucune charge prévue","No qualified slots for this day.":"Aucun créneau","No vehicles":"Aucun véhicule","No charging points":"Aucune borne","Loading":"Chargement","Error":"Erreur","No data":"Aucune donnée","No connection":"Déconnecté","Not ready":"Non prêt","Waiting":"En attente","Forecast":"Prévision","If connected now":"Si connecté maintenant","Expected":"Prévu","Not reserved":"Non réservé","Measured power unavailable":"Mesure indisponible","Vehicle plan":"Plan véhicule","Charger plan":"Plan borne","No forecast":"Aucune prévision","No vehicle":"Aucun véhicule","Tariff":"Tarif","Proposed · pale color":"Proposé","Accepted · solid color":"Accepté","Measured · physical source":"Mesuré","Indicative · dashed outline":"Indicatif","Add asset":"Ajouter un véhicule","Add charger":"Ajouter borne","Charging mode":"Mode de charge","Mode":"Mode","Plan":"Plan","Home Assistant":"Home Assistant","blue":"Bleu","orange":"Orange","green":"Vert","purple":"Violet","gold":"Or","teal":"Sarcelle","pink":"Rose","indigo":"Indigo","olive":"Olive","brown":"Marron","coral":"Corail","slate":"Ardoise","violet":"Mauve","lime":"Citron vert","salmon":"Saumon","cyan":"Cyan","wine":"Bordeaux","forest":"Vert forêt","peach":"Pêche","lavender":"Lavande","turquoise":"Turquoise","rust":"Rouille","navy":"Bleu marine","moss":"Vert mousse","Guest expired":"Invité expiré","Ready":"Prêt","No tariff":"Aucun tarif","No solar":"Pas de solaire","No deadline":"Pas d’échéance","No charging goal":"Aucune cible","Limited power":"Puissance limitée","No source":"Aucune source","No capacity":"Pas de capacité","Wiring unknown":"Câblage inconnu","Guest":"Invité","Charged":"Chargé","Charging":"Recharge","Stopped":"Arrêté","Confirmed":"Confirmé","No action":"Aucune action","Reason":"Motif","Energy":"Énergie","Repeat":"Répéter","Measured session energy":"Énergie de session","Last confirmed session":"Dernière session","Measured energy":"Énergie mesurée","Verified cost":"Coût","Current range":"Plage de courant","Measured confirmation":"Mesuré à","Control type":"Commande","On/off":"Marche/arrêt","Variable current":"Courant variable","Unverified":"Inconnu","No charger assigned":"Aucune borne","Target battery %":"Batterie cible %","Asset name":"Nom du véhicule","Asset type":"Type","Temporary guest":"Invité temporaire","Guest until":"Invité jusqu’à","Expected connection":"Connexion prévue","Save charging site":"Enregistrer le site","Save sources":"Enregistrer les sources","Maximum group kW":"Puissance max. kW","Group power ceiling kW":"Puissance max. kW","Site name":"Nom du site","Parallel chargers":"Bornes simultanées","Save electrical limits":"Enregistrer les limites","Electrical limits":"Limites","Battery data":"Source batterie","Rated power":"Puissance nominale","Phases":"Phases","Active session":"Session active","Add a chargeable asset":"Ajouter un véhicule","Create asset":"Ajouter","Cancel adding":"Annuler","Remove":"Supprimer","Effective charging power":"Puissance de charge effective","Car":"Voiture","Bicycle":"Vélo","Motorcycle":"Moto","Scooter":"Trottinette","Other":"Autre","No active plan":"Aucune charge planifiée","Confirm connected vehicle":"Confirmer le véhicule branché","Connected vehicle":"Véhicule branché","Not confirmed":"Non confirmé"},"da":{"Overview":"Overblik","Charging Plan":"Ladeplan","Chargeable Assets":"Køretøjer","Chargers":"Ladere","Settings":"Indstillinger","Charging plan":"Ladeplan","Charging overview":"Ladeoversigt","Refresh":"Opdater","Today":"I dag","Tomorrow":"I morgen","All chargers":"Alle ladere","Show labels":"Vis etiketter","Color by":"Farve efter","Indicative forecasting":"Prognose","Vehicle":"Køretøj","Charger":"Lader","Vehicle + Charger":"Køretøj + lader","Show (not reserved)":"Vis","Hide":"Skjul","Proposed":"Foreslået","Accepted":"Accepteret","Measured":"Målt","Indicative":"Vejledende","No vehicle selected":"Intet køretøj valgt","Connected":"Tilsluttet","Disconnected":"Ikke tilsluttet","Connection unknown":"Tilslutning ukendt","Vehicle unknown":"Køretøj ukendt","Unavailable":"Ikke tilgængelig","Unknown":"Ukendt","Not set":"Ikke angivet","Not assigned":"Ikke tildelt","Plan color":"Planfarve","Plan labels":"Planetiketter","Active chargers":"Aktive ladere","Actual power":"Aktuel effekt","Current price":"Aktuel pris","Charging strategy":"Ladetilstand","Charging site":"Ladested","Sources & bindings":"Kilder","Safety & limits":"Sikkerhed og grænser","Integrations":"Integrationer","Readiness":"Klar","Battery":"Batteri","Target":"Mål","Ready By":"Klar kl.","Priority":"Prioritet","Duration":"Varighed","Requested energy":"Ønsket energi","Charging intention":"Ladebehov","Charging priority":"Ladeprioritet","Connection":"Tilslutning","Selected vehicle":"Valgt køretøj","Assigned asset":"Tildelt køretøj","Actual current":"Aktuel strøm","Power":"Effekt","Source state":"Kildestatus","Status":"Status","Start charging":"Start opladning","Stop charging":"Stop opladning","Details":"Detaljer","Hide details":"Skjul detaljer","Edit":"Rediger","Saved":"Gemt","Pending":"Afventer","Rejected":"Afvist","Next planned session":"Næste planlagte opladning","Next action":"Næste handling","No active qualified vehicle plan":"Ingen aktiv ladeplan","No qualified slots for this day.":"Ingen ladetider","No vehicles":"Ingen køretøjer","No charging points":"Ingen ladere","Loading":"Indlæser","Error":"Fejl","No data":"Ingen data","No connection":"Ikke tilsluttet","Not ready":"Ikke klar","Waiting":"Venter","Forecast":"Prognose","If connected now":"Hvis tilsluttet nu","Expected":"Forventet","Not reserved":"Ikke reserveret","Measured power unavailable":"Ingen måledata","Vehicle plan":"Køretøjsplan","Charger plan":"Ladeplan","No forecast":"Ingen prognose","No vehicle":"Intet køretøj","Tariff":"Tarif","Proposed · pale color":"Foreslået","Accepted · solid color":"Accepteret","Measured · physical source":"Målt","Indicative · dashed outline":"Vejledende","Add asset":"Tilføj køretøj","Add charger":"Tilføj lader","Charging mode":"Ladetilstand","Mode":"Tilstand","Plan":"Plan","Home Assistant":"Home Assistant","blue":"Blå","orange":"Orange","green":"Grøn","purple":"Lilla","gold":"Guld","teal":"Blågrøn","pink":"Pink","indigo":"Indigo","olive":"Oliven","brown":"Brun","coral":"Koral","slate":"Skifer","violet":"Violet","lime":"Lime","salmon":"Laks","cyan":"Cyan","wine":"Vinrød","forest":"Skovgrøn","peach":"Fersken","lavender":"Lavendel","turquoise":"Turkis","rust":"Rust","navy":"Marineblå","moss":"Mosgrøn","Guest expired":"Gæst udløbet","Ready":"Klar","No tariff":"Ingen tarif","No solar":"Ingen sol","No deadline":"Ingen frist","No charging goal":"Intet lademål","Limited power":"Begrænset effekt","No source":"Ingen kilde","No capacity":"Ingen kapacitet","Wiring unknown":"Ukendt ledningsføring","Guest":"Gæst","Charged":"Opladet","Charging":"Oplader","Stopped":"Stoppet","Confirmed":"Bekræftet","No action":"Ingen handling","Reason":"Årsag","Energy":"Energi","Repeat":"Gentag","Measured session energy":"Målt sessionsenergi","Last confirmed session":"Sidste session","Measured energy":"Målt energi","Verified cost":"Bekræftet pris","Current range":"Strømområde","Measured confirmation":"Målt kl.","Control type":"Styringstype","On/off":"Til/fra","Variable current":"Variabel strøm","Unverified":"Ikke verificeret","No charger assigned":"Ingen lader valgt","Target battery %":"Målbatteri %","Asset name":"Køretøjsnavn","Asset type":"Køretøjstype","Temporary guest":"Midlertidig gæst","Guest until":"Gæst indtil","Expected connection":"Forventet tilslutning","Save charging site":"Gem ladested","Save sources":"Gem kilder","Maximum group kW":"Maks. effekt kW","Group power ceiling kW":"Effektgrænse kW","Site name":"Stedsnavn","Parallel chargers":"Samtidige ladere","Save electrical limits":"Gem elektriske grænser","Electrical limits":"Elektriske grænser","Battery data":"Batterikilde","Rated power":"Nominel effekt","Phases":"Faser","Active session":"Aktiv session","Add a chargeable asset":"Tilføj køretøj","Create asset":"Opret køretøj","Cancel adding":"Annuller","Remove":"Fjern","Effective charging power":"Effektiv ladeeffekt","Car":"Bil","Bicycle":"Cykel","Motorcycle":"Motorcykel","Scooter":"Scooter","Other":"Andet","No active plan":"Ingen aktiv ladeplan","Confirm connected vehicle":"Bekræft tilsluttet køretøj","Connected vehicle":"Tilsluttet køretøj","Not confirmed":"Ikke bekræftet"},"nb":{"Overview":"Oversikt","Charging Plan":"Ladeplan","Chargeable Assets":"Kjøretøy","Chargers":"Ladere","Settings":"Innstillinger","Charging plan":"Ladeplan","Charging overview":"Ladeoversikt","Refresh":"Oppdater","Today":"I dag","Tomorrow":"I morgen","All chargers":"Alle ladere","Show labels":"Vis etiketter","Color by":"Farge etter","Indicative forecasting":"Prognose","Vehicle":"Kjøretøy","Charger":"Lader","Vehicle + Charger":"Kjøretøy + lader","Show (not reserved)":"Vis","Hide":"Skjul","Proposed":"Foreslått","Accepted":"Godkjent","Measured":"Målt","Indicative":"Veiledende","No vehicle selected":"Ingen kjøretøy valgt","Connected":"Tilkoblet","Disconnected":"Ikke tilkoblet","Connection unknown":"Tilkobling ukjent","Vehicle unknown":"Kjøretøy ukjent","Unavailable":"Ikke tilgjengelig","Unknown":"Ukjent","Not set":"Ikke angitt","Not assigned":"Ikke tilordnet","Plan color":"Planfarge","Plan labels":"Planetiketter","Active chargers":"Aktive ladere","Actual power":"Faktisk effekt","Current price":"Gjeldende pris","Charging strategy":"Lademodus","Charging site":"Ladested","Sources & bindings":"Kilder","Safety & limits":"Sikkerhet og grenser","Integrations":"Integrasjoner","Readiness":"Klar","Battery":"Batteri","Target":"Mål","Ready By":"Klar innen","Priority":"Prioritet","Duration":"Varighet","Requested energy":"Ønsket energi","Charging intention":"Ladebehov","Charging priority":"Ladeprioritet","Connection":"Tilkobling","Selected vehicle":"Valgt kjøretøy","Assigned asset":"Tilordnet kjøretøy","Actual current":"Faktisk strøm","Power":"Effekt","Source state":"Kildestatus","Status":"Status","Start charging":"Start lading","Stop charging":"Stopp lading","Details":"Detaljer","Hide details":"Skjul detaljer","Edit":"Rediger","Saved":"Lagret","Pending":"Venter","Rejected":"Avvist","Next planned session":"Neste planlagte lading","Next action":"Neste handling","No active qualified vehicle plan":"Ingen aktiv ladeplan","No qualified slots for this day.":"Ingen ladetider","No vehicles":"Ingen kjøretøy","No charging points":"Ingen ladere","Loading":"Laster","Error":"Feil","No data":"Ingen data","No connection":"Ikke tilkoblet","Not ready":"Ikke klar","Waiting":"Venter","Forecast":"Prognose","If connected now":"Hvis tilkoblet nå","Expected":"Forventet","Not reserved":"Ikke reservert","Measured power unavailable":"Ingen måledata","Vehicle plan":"Kjøretøyplan","Charger plan":"Ladeplan","No forecast":"Ingen prognose","No vehicle":"Ingen kjøretøy","Tariff":"Pris","Proposed · pale color":"Foreslått","Accepted · solid color":"Godkjent","Measured · physical source":"Målt","Indicative · dashed outline":"Veiledende","Add asset":"Legg til kjøretøy","Add charger":"Legg til lader","Charging mode":"Lademodus","Mode":"Modus","Plan":"Plan","Home Assistant":"Home Assistant","blue":"Blå","orange":"Oransje","green":"Grønn","purple":"Lilla","gold":"Gull","teal":"Blågrønn","pink":"Rosa","indigo":"Indigo","olive":"Oliven","brown":"Brun","coral":"Korall","slate":"Skifer","violet":"Fiolett","lime":"Lime","salmon":"Laks","cyan":"Cyan","wine":"Vinrød","forest":"Skoggrønn","peach":"Fersken","lavender":"Lavendel","turquoise":"Turkis","rust":"Rust","navy":"Marineblå","moss":"Mosegrønn","Guest expired":"Gjest utløpt","Ready":"Klar","No tariff":"Ingen pris","No solar":"Ingen sol","No deadline":"Ingen frist","No charging goal":"Ingen lademål","Limited power":"Begrenset effekt","No source":"Ingen kilde","No capacity":"Ingen kapasitet","Wiring unknown":"Ukjent kabling","Guest":"Gjest","Charged":"Ladet","Charging":"Lader","Stopped":"Stoppet","Confirmed":"Bekreftet","No action":"Ingen handling","Reason":"Årsak","Energy":"Energi","Repeat":"Gjenta","Measured session energy":"Målt øktenergi","Last confirmed session":"Siste økt","Measured energy":"Målt energi","Verified cost":"Bekreftet kostnad","Current range":"Strømområde","Measured confirmation":"Målt kl.","Control type":"Styringstype","On/off":"Av/på","Variable current":"Variabel strøm","Unverified":"Ikke verifisert","No charger assigned":"Ingen lader valgt","Target battery %":"Batterimål %","Asset name":"Kjøretøynavn","Asset type":"Kjøretøytype","Temporary guest":"Midlertidig gjest","Guest until":"Gjest til","Expected connection":"Forventet tilkobling","Save charging site":"Lagre ladested","Save sources":"Lagre kilder","Maximum group kW":"Maks. effekt kW","Group power ceiling kW":"Effektgrense kW","Site name":"Stedsnavn","Parallel chargers":"Samtidige ladere","Save electrical limits":"Lagre grenser","Electrical limits":"Elektriske grenser","Battery data":"Batterikilde","Rated power":"Nominell effekt","Phases":"Faser","Active session":"Aktiv økt","Add a chargeable asset":"Legg til kjøretøy","Create asset":"Opprett kjøretøy","Cancel adding":"Avbryt","Remove":"Fjern","Effective charging power":"Effektiv ladeeffekt","Car":"Bil","Bicycle":"Sykkel","Motorcycle":"Motorsykkel","Scooter":"Sparkesykkel","Other":"Annet","No active plan":"Ingen aktiv ladeplan","Confirm connected vehicle":"Bekreft tilkoblet kjøretøy","Connected vehicle":"Tilkoblet kjøretøy","Not confirmed":"Ikke bekreftet"},"sv":{"Overview":"Översikt","Charging Plan":"Laddplan","Chargeable Assets":"Fordon","Chargers":"Laddare","Settings":"Inställningar","Charging plan":"Laddplan","Charging overview":"Laddöversikt","Refresh":"Uppdatera","Today":"I dag","Tomorrow":"I morgon","All chargers":"Alla laddare","Show labels":"Visa etiketter","Color by":"Färg efter","Indicative forecasting":"Prognos","Vehicle":"Fordon","Charger":"Laddare","Vehicle + Charger":"Fordon + laddare","Show (not reserved)":"Visa","Hide":"Dölj","Proposed":"Föreslaget","Accepted":"Godkänt","Measured":"Mätt","Indicative":"Preliminärt","No vehicle selected":"Inget fordon valt","Connected":"Ansluten","Disconnected":"Inte ansluten","Connection unknown":"Anslutning okänd","Vehicle unknown":"Fordon okänt","Unavailable":"Inte tillgänglig","Unknown":"Okänd","Not set":"Inte angiven","Not assigned":"Inte tilldelad","Plan color":"Planfärg","Plan labels":"Planetiketter","Active chargers":"Aktiva laddare","Actual power":"Faktisk effekt","Current price":"Aktuellt pris","Charging strategy":"Laddläge","Charging site":"Laddplats","Sources & bindings":"Källor","Safety & limits":"Säkerhet och gränser","Integrations":"Integrationer","Readiness":"Redo","Battery":"Batteri","Target":"Mål","Ready By":"Klar senast","Priority":"Prioritet","Duration":"Varaktighet","Requested energy":"Önskad energi","Charging intention":"Laddbehov","Charging priority":"Laddprioritet","Connection":"Anslutning","Selected vehicle":"Valt fordon","Assigned asset":"Tilldelat fordon","Actual current":"Faktisk ström","Power":"Effekt","Source state":"Källstatus","Status":"Status","Start charging":"Starta laddning","Stop charging":"Stoppa laddning","Details":"Detaljer","Hide details":"Dölj detaljer","Edit":"Ändra","Saved":"Sparat","Pending":"Väntar","Rejected":"Avvisat","Next planned session":"Nästa planerade laddning","Next action":"Nästa åtgärd","No active qualified vehicle plan":"Ingen aktiv laddplan","No qualified slots for this day.":"Inga laddtider","No vehicles":"Inga fordon","No charging points":"Inga laddare","Loading":"Läser in","Error":"Fel","No data":"Inga data","No connection":"Inte ansluten","Not ready":"Inte redo","Waiting":"Väntar","Forecast":"Prognos","If connected now":"Om ansluten nu","Expected":"Förväntad","Not reserved":"Inte reserverad","Measured power unavailable":"Inga mätdata","Vehicle plan":"Fordonsplan","Charger plan":"Laddplan","No forecast":"Ingen prognos","No vehicle":"Inget fordon","Tariff":"Pris","Proposed · pale color":"Föreslaget","Accepted · solid color":"Godkänt","Measured · physical source":"Mätt","Indicative · dashed outline":"Preliminärt","Add asset":"Lägg till fordon","Add charger":"Lägg till laddare","Charging mode":"Laddläge","Mode":"Läge","Plan":"Plan","Home Assistant":"Home Assistant","blue":"Blå","orange":"Orange","green":"Grön","purple":"Lila","gold":"Guld","teal":"Blågrön","pink":"Rosa","indigo":"Indigo","olive":"Oliv","brown":"Brun","coral":"Korall","slate":"Skiffer","violet":"Violett","lime":"Lime","salmon":"Lax","cyan":"Cyan","wine":"Vinröd","forest":"Skogsgrön","peach":"Persika","lavender":"Lavendel","turquoise":"Turkos","rust":"Rost","navy":"Marinblå","moss":"Mossgrön","Guest expired":"Gäst utgången","Ready":"Redo","No tariff":"Inget pris","No solar":"Ingen sol","No deadline":"Ingen tidsgräns","No charging goal":"Inget laddmål","Limited power":"Begränsad effekt","No source":"Ingen källa","No capacity":"Ingen kapacitet","Wiring unknown":"Okänd ledning","Guest":"Gäst","Charged":"Laddad","Charging":"Laddar","Stopped":"Stoppad","Confirmed":"Bekräftad","No action":"Ingen åtgärd","Reason":"Orsak","Energy":"Energi","Repeat":"Upprepa","Measured session energy":"Uppmätt sessionsenergi","Last confirmed session":"Senaste session","Measured energy":"Uppmätt energi","Verified cost":"Bekräftad kostnad","Current range":"Strömområde","Measured confirmation":"Mätt kl.","Control type":"Styrningstyp","On/off":"På/av","Variable current":"Variabel ström","Unverified":"Inte verifierad","No charger assigned":"Ingen laddare vald","Target battery %":"Batterimål %","Asset name":"Fordonsnamn","Asset type":"Fordonstyp","Temporary guest":"Tillfällig gäst","Guest until":"Gäst till","Expected connection":"Förväntad anslutning","Save charging site":"Spara laddplats","Save sources":"Spara källor","Maximum group kW":"Max. effekt kW","Group power ceiling kW":"Effektgräns kW","Site name":"Platsnamn","Parallel chargers":"Samtidiga laddare","Save electrical limits":"Spara gränser","Electrical limits":"Elektriska gränser","Battery data":"Batterikälla","Rated power":"Nominell effekt","Phases":"Faser","Active session":"Aktiv session","Add a chargeable asset":"Lägg till fordon","Create asset":"Skapa fordon","Cancel adding":"Avbryt","Remove":"Ta bort","Effective charging power":"Effektiv laddeffekt","Car":"Bil","Bicycle":"Cykel","Motorcycle":"Motorcykel","Scooter":"Elsparkcykel","Other":"Annat","No active plan":"Ingen aktiv laddplan","Confirm connected vehicle":"Bekräfta anslutet fordon","Connected vehicle":"Anslutet fordon","Not confirmed":"Inte bekräftat"},"de":{"Overview":"Übersicht","Charging Plan":"Ladeplan","Chargeable Assets":"Lade-Assets","Chargers":"Ladepunkte","Settings":"Einstellungen","Charging plan":"Ladeplan","Charging overview":"Ladeübersicht","Refresh":"Aktualisieren","Today":"Heute","Tomorrow":"Morgen","All chargers":"Alle Ladepunkte","Show labels":"Beschriftung","Color by":"Farbe nach","Indicative forecasting":"Prognose","Vehicle":"Asset","Charger":"Ladepunkt","Vehicle + Charger":"Asset + Ladepunkt","Show (not reserved)":"Anzeigen","Hide":"Ausblenden","Proposed":"Vorgeschlagen","Accepted":"Angenommen","Measured":"Gemessen","Indicative":"Unverbindlich","No vehicle selected":"Kein Asset gewählt","Connected":"Verbunden","Disconnected":"Nicht verbunden","Connection unknown":"Verbindung unbekannt","Vehicle unknown":"Asset unbekannt","Unavailable":"Nicht verfügbar","Unknown":"Unbekannt","Not set":"Nicht festgelegt","Not assigned":"Nicht zugewiesen","Plan color":"Planfarbe","Plan labels":"Planbeschriftung","Active chargers":"Aktive Ladepunkte","Actual power":"Ist-Leistung","Current price":"Aktueller Preis","Charging strategy":"Lademodus","Charging site":"Ladestandort","Solar production":"Solarproduktion","Home consumption":"Hausverbrauch","Grid power":"Netzleistung","Solar surplus":"Solarüberschuss","Future tariff intervals":"Zukünftige Preisintervalle","Current import price":"Aktueller Bezugspreis","Current export price":"Aktueller Einspeisepreis","Solar intervals":"Solarintervalle","Available surplus":"Verfügbarer Überschuss","Solar source":"Solarquelle","Grid direction":"Netzrichtung","Sources & bindings":"Quellen und Zuordnung","Safety & limits":"Sicherheit und Grenzen","Integrations":"Integrationen","Readiness":"Bereitschaft","Battery":"Batterie","Target":"Ziel","Ready By":"Bereit bis","Priority":"Priorität","Duration":"Dauer","Requested energy":"Energiebedarf","Charging intention":"Ladebedarf","Charging priority":"Ladepriorität","Connection":"Verbindung","Selected vehicle":"Ausgewähltes Asset","Assigned asset":"Zugeordnetes Asset","Actual current":"Ist-Strom","Power":"Leistung","Source state":"Quellenstatus","Status":"Status","Start charging":"Laden starten","Stop charging":"Laden stoppen","Details":"Details","Hide details":"Details schließen","Edit":"Bearbeiten","Saved":"Gespeichert","Pending":"Ausstehend","Rejected":"Abgelehnt","Next planned session":"Nächste Ladesitzung","Next action":"Nächste Aktion","No active qualified vehicle plan":"Kein aktiver Ladeplan","No qualified slots for this day.":"Keine Ladezeiten","No vehicles":"Keine Assets","No charging points":"Keine Ladepunkte","Loading":"Lädt","Error":"Fehler","No data":"Keine Daten","No connection":"Nicht verbunden","Not ready":"Nicht bereit","Waiting":"Warten","Forecast":"Prognose","If connected now":"Falls jetzt verbunden","Expected":"Erwartet","Not reserved":"Nicht reserviert","Measured power unavailable":"Keine Messdaten","Vehicle plan":"Assetplan","Charger plan":"Ladepunktplan","No forecast":"Keine Prognose","No vehicle":"Kein Asset","Tariff":"Tarif","Proposed · pale color":"Vorgeschlagen","Accepted · solid color":"Angenommen","Measured · physical source":"Gemessen","Indicative · dashed outline":"Unverbindlich","Add asset":"Asset hinzufügen","Add charger":"Ladepunkt hinzufügen","Charging mode":"Lademodus","Mode":"Modus","Plan":"Plan","Home Assistant":"Home Assistant","Guest expired":"Gast abgelaufen","Ready":"Bereit","No tariff":"Kein Tarif","No solar":"Kein Solar","No deadline":"Keine Frist","No charging goal":"Kein Ladeziel","Limited power":"Begrenzte Leistung","No source":"Keine Quelle","No capacity":"Keine Kapazität","Wiring unknown":"Verdrahtung unbekannt","Guest":"Gast","Charged":"Geladen","Charging":"Lädt","Stopped":"Gestoppt","Confirmed":"Bestätigt","No action":"Keine Aktion","Reason":"Grund","Energy":"Energie","Repeat":"Wiederholen","Measured session energy":"Gemessene Sitzungsenergie","Last confirmed session":"Letzte bestätigte Sitzung","Measured energy":"Gemessene Energie","Verified cost":"Verifizierte Kosten","Current range":"Strombereich","Measured confirmation":"Messzeit","Control type":"Steuerungstyp","On/off":"Ein/Aus","Variable current":"Variabler Strom","Unverified":"Nicht verifiziert","No charger assigned":"Kein Ladepunkt zugewiesen","Target battery %":"Batterieziel %","Asset name":"Assetname","Asset type":"Assettyp","Temporary guest":"Temporärer Gast","Guest until":"Gast bis","Expected connection":"Erwartete Verbindung","Save charging site":"Ladestandort speichern","Save sources":"Quellen speichern","Maximum group kW":"Maximale Gruppenleistung kW","Group power ceiling kW":"Gruppenleistungsgrenze kW","Site name":"Standortname","Parallel chargers":"Gleichzeitige Ladepunkte","Save electrical limits":"Elektrische Grenzen speichern","Electrical limits":"Elektrische Grenzen","Battery data":"Batteriedaten","Rated power":"Nennleistung","Phases":"Phasen","Active session":"Aktive Sitzung","Add a chargeable asset":"Lade-Asset hinzufügen","Create asset":"Asset erstellen","Cancel adding":"Abbrechen","Remove":"Entfernen","blue":"Blau","orange":"Orange","green":"Grün","purple":"Lila","gold":"Gold","teal":"Blaugrün","pink":"Rosa","indigo":"Indigo","olive":"Oliv","brown":"Braun","coral":"Koralle","slate":"Schiefer","violet":"Violett","lime":"Limette","salmon":"Lachs","cyan":"Cyan","wine":"Weinrot","forest":"Waldgrün","peach":"Pfirsich","lavender":"Lavendel","turquoise":"Türkis","rust":"Rost","navy":"Marineblau","moss":"Moosgrün","Effective charging power":"Effektive Ladeleistung","Car":"Auto","Bicycle":"Fahrrad","Motorcycle":"Motorrad","Scooter":"Roller","Other":"Sonstiges","No active plan":"Kein aktiver Ladeplan","Confirm connected vehicle":"Angeschlossenes Fahrzeug bestätigen","Connected vehicle":"Angeschlossenes Fahrzeug","Not confirmed":"Nicht bestätigt"},"es":{"Overview":"Resumen","Charging Plan":"Plan de carga","Chargeable Assets":"Activos de carga","Chargers":"Puntos de carga","Settings":"Ajustes","Charging plan":"Plan de carga","Charging overview":"Resumen de carga","Refresh":"Actualizar","Today":"Hoy","Tomorrow":"Mañana","All chargers":"Todos los puntos","Show labels":"Mostrar etiquetas","Color by":"Color por","Indicative forecasting":"Previsión","Vehicle":"Activo","Charger":"Punto de carga","Vehicle + Charger":"Activo + punto","Show (not reserved)":"Mostrar","Hide":"Ocultar","Proposed":"Propuesto","Accepted":"Aceptado","Measured":"Medido","Indicative":"Indicativo","No vehicle selected":"Ningún activo seleccionado","Connected":"Conectado","Disconnected":"Desconectado","Connection unknown":"Conexión desconocida","Vehicle unknown":"Activo desconocido","Unavailable":"No disponible","Unknown":"Desconocido","Not set":"Sin definir","Not assigned":"Sin asignar","Plan color":"Color del plan","Plan labels":"Etiquetas del plan","Active chargers":"Puntos activos","Actual power":"Potencia real","Current price":"Precio actual","Charging strategy":"Modo de carga","Charging site":"Instalación de carga","Sources & bindings":"Fuentes y asignación","Safety & limits":"Seguridad y límites","Integrations":"Integraciones","Readiness":"Preparación","Battery":"Batería","Target":"Objetivo","Ready By":"Listo para","Priority":"Prioridad","Duration":"Duración","Requested energy":"Energía solicitada","Charging intention":"Necesidad de carga","Charging priority":"Prioridad de carga","Connection":"Conexión","Selected vehicle":"Activo seleccionado","Assigned asset":"Activo asignado","Actual current":"Corriente real","Power":"Potencia","Source state":"Estado de fuente","Status":"Estado","Start charging":"Iniciar carga","Stop charging":"Detener carga","Details":"Detalles","Hide details":"Cerrar detalles","Edit":"Editar","Saved":"Guardado","Pending":"Pendiente","Rejected":"Rechazado","Next planned session":"Próxima carga","Next action":"Siguiente acción","No active qualified vehicle plan":"Sin plan activo","No qualified slots for this day.":"Sin franjas de carga","No vehicles":"Sin activos","No charging points":"Sin puntos de carga","Loading":"Cargando","Error":"Error","No data":"Sin datos","No connection":"Sin conexión","Not ready":"No preparado","Waiting":"Esperando","Forecast":"Previsión","If connected now":"Si se conecta ahora","Expected":"Previsto","Not reserved":"No reservado","Measured power unavailable":"Sin datos medidos","Vehicle plan":"Plan por activo","Charger plan":"Plan por punto","No forecast":"Sin previsión","No vehicle":"Sin activo","Tariff":"Tarifa","Proposed · pale color":"Propuesto","Accepted · solid color":"Aceptado","Measured · physical source":"Medido","Indicative · dashed outline":"Indicativo","Add asset":"Añadir activo","Add charger":"Añadir punto","Charging mode":"Modo de carga","Mode":"Modo","Plan":"Plan","Home Assistant":"Home Assistant","Guest expired":"Invitado caducado","Ready":"Listo","No tariff":"Sin tarifa","No solar":"Sin energía solar","No deadline":"Sin plazo","No charging goal":"Sin objetivo","Limited power":"Potencia limitada","No source":"Sin fuente","No capacity":"Sin capacidad","Wiring unknown":"Cableado desconocido","Guest":"Invitado","Charged":"Cargado","Charging":"Cargando","Stopped":"Detenido","Confirmed":"Confirmado","No action":"Sin acción","Reason":"Motivo","Energy":"Energía","Repeat":"Repetir","Measured session energy":"Energía medida de sesión","Last confirmed session":"Última sesión confirmada","Measured energy":"Energía medida","Verified cost":"Coste verificado","Current range":"Rango de corriente","Measured confirmation":"Confirmación medida","Control type":"Tipo de control","On/off":"Encendido/apagado","Variable current":"Corriente variable","Unverified":"No verificado","No charger assigned":"Sin punto asignado","Target battery %":"Batería objetivo %","Asset name":"Nombre del activo","Asset type":"Tipo de activo","Temporary guest":"Invitado temporal","Guest until":"Invitado hasta","Expected connection":"Conexión prevista","Save charging site":"Guardar instalación","Save sources":"Guardar fuentes","Maximum group kW":"Potencia máxima del grupo kW","Group power ceiling kW":"Límite del grupo kW","Site name":"Nombre del lugar","Parallel chargers":"Puntos simultáneos","Save electrical limits":"Guardar límites","Electrical limits":"Límites eléctricos","Battery data":"Datos de batería","Rated power":"Potencia nominal","Phases":"Fases","Active session":"Sesión activa","Add a chargeable asset":"Añadir activo de carga","Create asset":"Crear activo","Cancel adding":"Cancelar","Remove":"Eliminar","blue":"Azul","orange":"Naranja","green":"Verde","purple":"Morado","gold":"Dorado","teal":"Verde azulado","pink":"Rosa","indigo":"Índigo","olive":"Oliva","brown":"Marrón","coral":"Coral","slate":"Pizarra","violet":"Violeta","lime":"Lima","salmon":"Salmón","cyan":"Cian","wine":"Granate","forest":"Verde bosque","peach":"Melocotón","lavender":"Lavanda","turquoise":"Turquesa","rust":"Óxido","navy":"Azul marino","moss":"Verde musgo","Effective charging power":"Potencia efectiva de carga","Car":"Coche","Bicycle":"Bicicleta","Motorcycle":"Motocicleta","Scooter":"Patinete","Other":"Otro","No active plan":"Sin plan activo","Confirm connected vehicle":"Confirmar vehículo conectado","Connected vehicle":"Vehículo conectado","Not confirmed":"Sin confirmar"}};
const MC_DEPTHS=["Basic","Advanced","Expert"];
for(const [lang,labels] of Object.entries({
  nl:["Basis","Geavanceerd","Expert","Detailniveau"],fr:["Essentiel","Avancé","Expert","Niveau de détail"],
  da:["Basis","Avanceret","Ekspert","Detaljeniveau"],nb:["Grunnleggende","Avansert","Ekspert","Detaljnivå"],
  sv:["Grundläggande","Avancerat","Expert","Detaljnivå"],de:["Basis","Erweitert","Experte","Detailstufe"],
  es:["Básico","Avanzado","Experto","Nivel de detalle"]
})){
  if(MC_TEXT[lang])Object.assign(MC_TEXT[lang],Object.fromEntries([...MC_DEPTHS,"Detail level"].map((key,i)=>[key,labels[i]])));
}
for(const [lang,label] of Object.entries({
  nl:"Opslaan vereist beheerdersrechten in Home Assistant",
  fr:"L’enregistrement nécessite les droits administrateur Home Assistant",
  da:"Lagring kræver administratorrettigheder i Home Assistant",
  nb:"Lagring krever administratorrettigheter i Home Assistant",
  sv:"Sparning kräver administratörsbehörighet i Home Assistant",
  de:"Speichern erfordert Administratorrechte in Home Assistant",
  es:"Guardar requiere permisos de administrador de Home Assistant"
}))if(MC_TEXT[lang])MC_TEXT[lang]["Save requires Home Assistant administrator permission"]=label;
for(const [locale,entries] of Object.entries({"nl":{"Elapsed time":"Verstreken tijd","Observed draw time":"Waargenomen laadduur","Confirmed session coverage":"Dekking bevestigde sessies","History days missing":"Historische dagen ontbreken","Archive slices missing":"Archiefintervallen ontbreken","No monitored interval":"Geen gemonitorde periode","Missing measurements":"Metingen ontbreken","Missing tariffs":"Tarieven ontbreken","Unresolved vehicle attribution":"Voertuigtoewijzing onzeker","Session scope incomplete":"Sessiedekking onvolledig"},"fr":{"Elapsed time":"Temps écoulé","Observed draw time":"Durée de charge observée","Confirmed session coverage":"Couverture des sessions confirmées","History days missing":"Jours historiques manquants","Archive slices missing":"Intervalles archivés manquants","No monitored interval":"Aucune période surveillée","Missing measurements":"Mesures manquantes","Missing tariffs":"Tarifs manquants","Unresolved vehicle attribution":"Attribution au véhicule incertaine","Session scope incomplete":"Périmètre des sessions incomplet"},"de":{"Elapsed time":"Verstrichene Zeit","Observed draw time":"Beobachtete Ladedauer","Confirmed session coverage":"Abdeckung bestätigter Sitzungen","History days missing":"Historische Tage fehlen","Archive slices missing":"Archivintervalle fehlen","No monitored interval":"Kein überwachter Zeitraum","Missing measurements":"Messwerte fehlen","Missing tariffs":"Tarife fehlen","Unresolved vehicle attribution":"Fahrzeugzuordnung unklar","Session scope incomplete":"Sitzungsumfang unvollständig"},"es":{"Elapsed time":"Tiempo transcurrido","Observed draw time":"Tiempo de carga observado","Confirmed session coverage":"Cobertura de sesiones confirmadas","History days missing":"Faltan días históricos","Archive slices missing":"Faltan intervalos archivados","No monitored interval":"Sin periodo monitorizado","Missing measurements":"Faltan mediciones","Missing tariffs":"Faltan tarifas","Unresolved vehicle attribution":"Atribución al vehículo incierta","Session scope incomplete":"Alcance de sesiones incompleto"},"da":{"Elapsed time":"Forløbet tid","Observed draw time":"Observeret ladetid","Confirmed session coverage":"Dækning af bekræftede sessioner","History days missing":"Historiske dage mangler","Archive slices missing":"Arkivintervaller mangler","No monitored interval":"Ingen overvåget periode","Missing measurements":"Målinger mangler","Missing tariffs":"Tariffer mangler","Unresolved vehicle attribution":"Usikker køretøjstilknytning","Session scope incomplete":"Sessionsomfang ufuldstændigt"},"nb":{"Elapsed time":"Medgått tid","Observed draw time":"Observert ladetid","Confirmed session coverage":"Dekning av bekreftede økter","History days missing":"Historiske dager mangler","Archive slices missing":"Arkivintervaller mangler","No monitored interval":"Ingen overvåket periode","Missing measurements":"Målinger mangler","Missing tariffs":"Tariffer mangler","Unresolved vehicle attribution":"Usikker kjøretøytilordning","Session scope incomplete":"Øktomfang ufullstendig"},"sv":{"Elapsed time":"Förfluten tid","Observed draw time":"Observerad laddtid","Confirmed session coverage":"Täckning av bekräftade sessioner","History days missing":"Historiska dagar saknas","Archive slices missing":"Arkivintervall saknas","No monitored interval":"Ingen övervakad period","Missing measurements":"Mätvärden saknas","Missing tariffs":"Tariffer saknas","Unresolved vehicle attribution":"Osäker fordonstilldelning","Session scope incomplete":"Sessionsomfattning ofullständig"}}))
  Object.assign(MC_TEXT[locale],entries);
for(const [locale,entries] of Object.entries({"nl":{"Modeled plan · energy cost":"Berekend plan · energiekost","Difference vs initial plan":"Verschil met initieel plan","Not a bill or measured saving":"Geen factuur of gemeten besparing","Cost valuation unavailable":"Kostenraming niet beschikbaar","Missing days before entry creation":"Ontbrekende dagen vóór aanmaak integratie","Missing days since entry creation":"Ontbrekende dagen sinds aanmaak integratie","Planned charging runs":"Geplande laadblokken","Owned continuation retained":"Actieve laadsessie behouden"},"fr":{"Modeled plan · energy cost":"Plan modélisé · coût énergétique","Difference vs initial plan":"Écart par rapport au plan initial","Not a bill or measured saving":"Ni facture ni économie mesurée","Cost valuation unavailable":"Estimation des coûts indisponible","Missing days before entry creation":"Jours manquants avant la création de l’intégration","Missing days since entry creation":"Jours manquants depuis la création de l’intégration","Planned charging runs":"Séquences de charge prévues","Owned continuation retained":"Continuité de charge conservée"},"de":{"Modeled plan · energy cost":"Modellierter Plan · Energiekosten","Difference vs initial plan":"Differenz zum ursprünglichen Plan","Not a bill or measured saving":"Keine Rechnung oder gemessene Einsparung","Cost valuation unavailable":"Kostenschätzung nicht verfügbar","Missing days before entry creation":"Fehlende Tage vor Einrichtung","Missing days since entry creation":"Fehlende Tage seit Einrichtung","Planned charging runs":"Geplante Ladeblöcke","Owned continuation retained":"Laufender Ladevorgang beibehalten"},"es":{"Modeled plan · energy cost":"Plan modelado · coste energético","Difference vs initial plan":"Diferencia respecto al plan inicial","Not a bill or measured saving":"No es una factura ni un ahorro medido","Cost valuation unavailable":"Estimación de costes no disponible","Missing days before entry creation":"Días ausentes antes de crear la integración","Missing days since entry creation":"Días ausentes desde la creación de la integración","Planned charging runs":"Bloques de carga previstos","Owned continuation retained":"Continuidad de carga conservada"},"da":{"Modeled plan · energy cost":"Beregnet plan · energiomkostning","Difference vs initial plan":"Forskel fra oprindelig plan","Not a bill or measured saving":"Ikke en regning eller målt besparelse","Cost valuation unavailable":"Omkostningsestimat utilgængeligt","Missing days before entry creation":"Manglende dage før integrationens oprettelse","Missing days since entry creation":"Manglende dage siden integrationens oprettelse","Planned charging runs":"Planlagte ladeforløb","Owned continuation retained":"Aktivt ladeforløb bevaret"},"nb":{"Modeled plan · energy cost":"Beregnet plan · energikostnad","Difference vs initial plan":"Forskjell fra opprinnelig plan","Not a bill or measured saving":"Ikke en faktura eller målt besparelse","Cost valuation unavailable":"Kostnadsestimat utilgjengelig","Missing days before entry creation":"Manglende dager før integrasjonen ble opprettet","Missing days since entry creation":"Manglende dager siden integrasjonen ble opprettet","Planned charging runs":"Planlagte ladeforløp","Owned continuation retained":"Aktiv lading videreført"},"sv":{"Modeled plan · energy cost":"Beräknad plan · energikostnad","Difference vs initial plan":"Skillnad mot ursprunglig plan","Not a bill or measured saving":"Inte en faktura eller uppmätt besparing","Cost valuation unavailable":"Kostnadsuppskattning saknas","Missing days before entry creation":"Saknade dagar före integrationens skapande","Missing days since entry creation":"Saknade dagar sedan integrationens skapande","Planned charging runs":"Planerade laddblock","Owned continuation retained":"Pågående laddning bibehållen"}}))
  Object.assign(MC_TEXT[locale],entries);
function mcTr(value){
  const raw=String(value);
  return MC_TEXT[mcLanguage]?.[raw]||raw;
}
function mcFinanceOwnerName(uid,configured,ids){
  const name=configured.find(row=>row.id===uid)?.name||uid;
  // Apex toggles by series name. Disambiguate collisions including retired IDs,
  // not just currently configured names.
  const duplicates=ids.filter(id=>(configured.find(row=>row.id===id)?.name||id)===name);
  return duplicates.length>1?name+" ("+uid+")":name;
}
function mcOwnerColor(kind,id,configuration,palette){
  const rows=kind==="charger"?configuration?.chargers:configuration?.assets;
  const found=(rows||[]).find(x=>x.id===id);
  return found?.plan_color&&palette?.[found.plan_color]||
    "var(--secondary-text-color,#757d87)";
}

const MC_MODE_SELECT={
  Automatic:"automatic",Solar:"solar",Economy:"economy",
  "Ready By":"ready_by","Force Charge":"force_charge",Off:"off"
};
const MC_REASONS={
  DISCONNECTED:"Disconnected",CONNECTION_UNCONFIRMED:"Connection unknown",
  NO_CHARGEABLE_ASSET:"No vehicle",TEMPORARY_ASSET_EXPIRED:"Guest expired",
  OFF:"Off",PROPOSED:"Proposed",TARGET_MET:"Ready",PRICE_UNAVAILABLE:"No tariff",
  SOLAR_UNAVAILABLE:"No solar",DEADLINE_UNKNOWN:"No deadline",
  DEMAND_UNKNOWN:"Charging demand unknown",NO_CHARGING_GOAL:"No charging goal",
  BATTERY_CAPACITY_NOT_CONFIGURED:"Set battery capacity",CHARGE_EFFICIENCY_NOT_CONFIGURED:"Set charging efficiency",
  SOC_SOURCE_UNAVAILABLE:"Battery level unavailable",ASSET_SOC_UNAVAILABLE:"Battery level unavailable",
  SOC_PRIORITY_SOURCE_UNAVAILABLE:"Battery level unavailable",INSUFFICIENT_CAPACITY_OR_TIME:"Limited power",
  SOURCE_NOT_SELECTED:"No source",BINDING_CAPACITY_UNAVAILABLE:"No capacity",
  SOURCE_STALE:"Data not up to date",SOURCE_RESTORED:"Data not up to date",SOURCE_UNAVAILABLE:"Unavailable",
  SOURCE_MISSING:"No source",CHARGER_SOURCE_UNAVAILABLE:"Charger unavailable",
  PHASE_WIRING_UNVERIFIED:"Wiring unknown",NO_ASSIGNED_ASSET:"No vehicle",
  VARIABLE_CURRENT_CAPABILITY_UNVERIFIED:"Check charger current range and wiring",
  CHARGER_CAPABILITY_UNQUALIFIED:"Check charger setup",
  CURRENT_RANGE_UNVERIFIED:"Check charger current range",
  ELECTRICAL_WIRING_UNVERIFIED:"Check charger phases and voltage",
  NATIVE_CURRENT_CAPABILITY_UNVERIFIED:"Check native current control",
  CURRENT_PLUG_ASSET_UNCONFIRMED:"Connection or assignment changed",
  EXTERNAL_WRITER_OWNS_CHARGER:"Inactive",
  CHARGER_INACTIVE:"Inactive",
  PHYSICAL_COMMISSIONING_REQUIRED:"Inactive",
  NATIVE_CURRENT_UNIT_UNSUPPORTED:"Current control must use A",
  PHYSICAL_CONNECTION_UNVERIFIED:"Connection not verified",
  INDEPENDENT_POWER_UNAVAILABLE:"Power measurement missing",
  NATIVE_SWITCH_REQUIRED:"Charger control missing",
  MANUAL_START_REQUIRES_FORCE_CHARGE:"Select Force Charge",
  CONTROL_STATE_UNVERIFIED:"Control state unverified",
  INTEGRATION_UNLOADING:"Integration restarting",
  FILE_SOURCE_NOT_APPLIED:"Current configuration file not applied",
  ENABLED_WAITING_FOR_VEHICLE:"Waiting for vehicle",
  PREVIOUS_COMMAND_UNCONFIRMED:"Previous command unresolved",
  UNRESOLVED_PREVIOUS_CHARGE_INTENT:"Previous command unresolved",
  SOC_TARGET_DROPPED_AFTER_COMPLETION:"Charging goal closed",
  ASSET_MEASURED_PROGRESS_UNAVAILABLE:"Previous progress unknown",
  ASSET_DURATION_PROGRESS_UNAVAILABLE:"Previous progress unknown",
  BUDGET_MEASURED_PROGRESS_UNAVAILABLE:"Previous progress unknown",
  PHYSICAL_PHASES_UNVERIFIED:"Wiring unknown",
  NATIVE_SWITCH_UNAVAILABLE:"Charger unavailable",
  CONTROL_SOURCE_MISSING:"No source",CONTROL_SOURCE_UNKNOWN:"Unknown",
  CONTROL_SOURCE_UNAVAILABLE:"Charger unavailable",CONTROL_SOURCE_INVALID:"Charger control missing",
  SESSION_CHANGED_REOPEN_CHARGING:"Session changed; reopen charging options",
  MANUAL_ONE_OFF_NOT_AVAILABLE:"Unavailable"

};
function mcReason(value){
  if(MC_REASONS[value])return mcTr(MC_REASONS[value]);
  // Unknown structured native reasons must not be disguised as a generic
  // 'Unavailable': preserve recoverable meaning without guessing success.
  if(typeof value==="string"&&/^[A-Z][A-Z0-9_]{2,100}$/.test(value)){
    return value.toLowerCase().replace(/_/g," ")
      .replace(/^./,first=>first.toUpperCase());
  }
  return mcTr("Unavailable");
}
for(const [locale,label] of Object.entries({nl:"Gegevens niet actueel",fr:"Données non actualisées",da:"Data ikke opdateret",nb:"Data ikke oppdatert",sv:"Data inte uppdaterade",de:"Daten nicht aktuell",es:"Datos sin actualizar"}))MC_TEXT[locale]["Data not up to date"]=label;
for(const [locale,label] of Object.entries({nl:"Dagen met metingen",fr:"Jours avec mesures",da:"Dage med målinger",nb:"Dager med målinger",sv:"Dagar med mätningar",de:"Tage mit Messwerten",es:"Días con mediciones"}))MC_TEXT[locale]["Days with measurements"]=label;
for(const [locale,label] of Object.entries({nl:"Integratie herstart",fr:"Redémarrage de l’intégration",da:"Integrationen genstarter",nb:"Integrasjonen starter på nytt",sv:"Integrationen startas om",de:"Integration wird neu gestartet",es:"Reinicio de la integración"}))MC_TEXT[locale]["Integration restarting"]=label;
for(const [locale,label] of Object.entries({nl:"Doel haalbaar indien tijdig aangesloten",fr:"Objectif atteignable si connecté à temps",da:"Mål kan nås ved rettidig tilslutning",nb:"Mål kan nås ved tilkobling i tide",sv:"Målet kan nås vid anslutning i tid",de:"Ziel erreichbar bei rechtzeitigem Anschluss",es:"Objetivo alcanzable si se conecta a tiempo"}))MC_TEXT[locale]["Goal achievable if connected in time"]=label;
for(const [locale,label] of Object.entries({nl:"Voertuig niet aangesloten",fr:"Véhicule non connecté",da:"Køretøj ikke tilsluttet",nb:"Kjøretøy ikke tilkoblet",sv:"Fordon inte anslutet",de:"Fahrzeug nicht angeschlossen",es:"Vehículo no conectado"}))MC_TEXT[locale]["Vehicle not connected"]=label;
for(const [locale,label] of Object.entries({nl:"Wacht op voertuig",fr:"En attente du véhicule",da:"Venter på køretøj",nb:"Venter på kjøretøy",sv:"Väntar på fordon",de:"Wartet auf Fahrzeug",es:"Esperando al vehículo"}))MC_TEXT[locale]["Waiting for vehicle"]=label;
const MC_TABS = ["Overview", "Charging Plan", "Chargeable Assets", "Chargers", "Finance & Consumption", "Settings"];
for(const [locale,labels] of Object.entries({
  nl:["Kosten & verbruik","Naar kosten en verbruik","Totaal","Laadopties"],
  fr:["Coûts et consommation","Voir les coûts et la consommation","Total","Options de charge"],
  da:["Omkostninger og forbrug","Se omkostninger og forbrug","Total","Ladevalg"],
  nb:["Kostnader og forbruk","Se kostnader og forbruk","Totalt","Ladevalg"],
  sv:["Kostnader och förbrukning","Visa kostnader och förbrukning","Totalt","Laddningsalternativ"],
  de:["Kosten & Verbrauch","Kosten und Verbrauch anzeigen","Gesamt","Ladeoptionen"],
  es:["Costes y consumo","Ver costes y consumo","Total","Opciones de carga"]
}))Object.assign(MC_TEXT[locale],Object.fromEntries(["Finance & Consumption","View finance","Total","Charging options"].map((key,i)=>[key,labels[i]])));
for(const [locale,labels] of Object.entries({
  nl:["Vrije periode","Toon periode","Verbruik en kosten per periode","Terug naar groepen","Geselecteerde periode","Financiële momentopname"],
  fr:["Période personnalisée","Afficher la période","Consommation et coûts par période","Retour aux groupes","Période sélectionnée","Données financières au"],
  da:["Valgfri periode","Vis periode","Forbrug og omkostninger pr. periode","Tilbage til grupper","Valgt periode","Finansielt øjebliksbillede"],
  nb:["Valgfri periode","Vis periode","Forbruk og kostnader per periode","Tilbake til grupper","Valgt periode","Finansiell status"],
  sv:["Valfri period","Visa period","Förbrukning och kostnad per period","Tillbaka till grupper","Vald period","Ekonomisk ögonblicksbild"],
  de:["Eigener Zeitraum","Zeitraum anzeigen","Verbrauch und Kosten je Zeitraum","Zurück zu Gruppen","Ausgewählter Zeitraum","Finanzdaten vom"],
  es:["Período personalizado","Mostrar período","Consumo y coste por período","Volver a grupos","Período seleccionado","Datos financieros a fecha"]
}))Object.assign(MC_TEXT[locale],Object.fromEntries(["Custom period","Apply period","Consumption and cost over time","Back to groups","Selected period","Finance snapshot"].map((key,i)=>[key,labels[i]])));
for(const [locale,labels] of Object.entries({
  nl:["Laden aanpassen","Aanpassing toepassen","Huidig doel behouden","Huidig vermogen behouden","Resterende tijd","Resterende energie","Resterend budget"],
  fr:["Ajuster la charge","Appliquer","Conserver l’objectif actuel","Conserver la puissance actuelle","Temps restant","Énergie restante","Budget restant"],
  da:["Juster opladning","Anvend ændring","Behold nuværende mål","Behold nuværende effekt","Resterende tid","Resterende energi","Resterende budget"],
  nb:["Juster lading","Bruk endring","Behold nåværende mål","Behold nåværende effekt","Gjenværende tid","Gjenværende energi","Gjenværende budsjett"],
  sv:["Justera laddning","Tillämpa ändring","Behåll nuvarande mål","Behåll nuvarande effekt","Återstående tid","Återstående energi","Återstående budget"],
  de:["Laden anpassen","Änderung anwenden","Aktuelles Ziel beibehalten","Aktuelle Leistung beibehalten","Restzeit","Restenergie","Restbudget"],
  es:["Ajustar carga","Aplicar ajuste","Mantener objetivo actual","Mantener potencia actual","Tiempo restante","Energía restante","Presupuesto restante"]
}))Object.assign(MC_TEXT[locale],Object.fromEntries(["Adjust charging","Apply charging adjustment","Keep current goal","Keep current power","Remaining time","Remaining energy","Remaining budget"].map((key,i)=>[key,labels[i]])));
// Pause is a persistent Charger admission hold, not a second strategy.
for (const [locale, terms] of Object.entries({
  nl:{"Pause charging":"Laden pauzeren","Resume charging":"Laden hervatten","Paused":"Gepauzeerd","Ready for next plan":"Klaar voor volgend laadplan"},
  fr:{"Pause charging":"Mettre en pause","Resume charging":"Reprendre","Paused":"En pause","Ready for next plan":"Prêt pour le prochain plan"},
  da:{"Pause charging":"Sæt opladning på pause","Resume charging":"Genoptag opladning","Paused":"Sat på pause","Ready for next plan":"Klar til næste plan"},
  nb:{"Pause charging":"Sett lading på pause","Resume charging":"Gjenoppta lading","Paused":"Pauset","Ready for next plan":"Klar for neste plan"},
  sv:{"Pause charging":"Pausa laddning","Resume charging":"Återuppta laddning","Paused":"Pausad","Ready for next plan":"Klar för nästa plan"},
  de:{"Pause charging":"Laden pausieren","Resume charging":"Laden fortsetzen","Paused":"Pausiert","Ready for next plan":"Bereit für den nächsten Plan"},
  es:{"Pause charging":"Pausar carga","Resume charging":"Reanudar carga","Paused":"En pausa","Ready for next plan":"Listo para el próximo plan"}
}))Object.assign(MC_TEXT[locale],terms);
for(const [locale,translations] of Object.entries({
  nl:{"Configure in Home Assistant":"Configureren in Home Assistant","Selected":"Geselecteerd"},
  fr:{"Configure in Home Assistant":"Configurer dans Home Assistant","Selected":"Sélectionné"},
  da:{"Configure in Home Assistant":"Konfigurer i Home Assistant","Selected":"Valgt"},
  nb:{"Configure in Home Assistant":"Konfigurer i Home Assistant","Selected":"Valgt"},
  sv:{"Configure in Home Assistant":"Konfigurera i Home Assistant","Selected":"Vald"},
  de:{"Configure in Home Assistant":"In Home Assistant konfigurieren","Selected":"Ausgewählt"},
  es:{"Configure in Home Assistant":"Configurar en Home Assistant","Selected":"Seleccionado"}
}))Object.assign(MC_TEXT[locale],translations);
for(const [locale,label] of Object.entries({nl:"Wijzigingen worden toegepast zodra dit veilig kan",fr:"Les modifications sont appliquées dès que possible en toute sécurité",de:"Änderungen werden angewendet, sobald dies sicher möglich ist",es:"Los cambios se aplican cuando sea seguro",da:"Ændringer anvendes, når det er sikkert",nb:"Endringer tas i bruk når det er trygt",sv:"Ändringar tillämpas när det är säkert"}))MC_TEXT[locale]["Changes are applied when safe"]=label;
for(const [locale,label] of Object.entries({nl:"Opgeslagen · wacht op veilige toepassing",fr:"Enregistré · en attente d’application sûre",de:"Gespeichert · sichere Anwendung ausstehend",es:"Guardado · pendiente de aplicación segura",da:"Gemt · afventer sikker anvendelse",nb:"Lagret · venter på sikker anvendelse",sv:"Sparat · väntar på säker tillämpning"}))MC_TEXT[locale]["Saved · waiting for safe application"]=label;
for(const [locale,label] of Object.entries({nl:"Kies het cumulatieve importregister, niet een teller die per sessie of interval reset.",fr:"Choisissez le registre cumulatif d’import, pas un compteur réinitialisé à chaque session ou intervalle.",de:"Wählen Sie den kumulativen Bezugszähler, keinen Sitzungs- oder Intervallzähler.",es:"Elija el registro acumulativo de importación, no un contador que se reinicie por sesión o intervalo.",da:"Vælg den kumulative importmåler, ikke en måler der nulstilles pr. session eller interval.",nb:"Velg det kumulative importregisteret, ikke en måler som nullstilles per økt eller intervall.",sv:"Välj det kumulativa importregistret, inte en mätare som nollställs per session eller intervall."}))MC_TEXT[locale]["Select the cumulative import register, not a counter that resets per session or interval."]=label;
for(const [locale,label] of Object.entries({"nl":"Gemeten sessievermogen als prognose","fr":"Prévision selon la puissance mesurée de la session","da":"Prognose fra målt sessionseffekt","nb":"Prognose fra målt økteffekt","sv":"Prognos från uppmätt sessionseffekt","de":"Prognose aus gemessener Sitzungsleistung","es":"Previsión según la potencia medida de la sesión"}))MC_TEXT[locale]["Forecast from measured session power"]=label;
for(const [locale,label] of Object.entries({"nl":"Geplande laadkosten","fr":"Coût de recharge prévu","da":"Planlagte ladeomkostninger","nb":"Planlagt ladekostnad","sv":"Planerad laddkostnad","de":"Geplante Ladekosten","es":"Coste de carga previsto"}))MC_TEXT[locale]["Planned charging cost"]=label;
for(const [locale,labels] of Object.entries({"nl":["Actuele sessiekosten","Laatste sessiekosten"],"fr":["Coût de la session active","Coût de la dernière session"],"da":["Aktuelle sessionsomkostninger","Seneste sessionsomkostninger"],"nb":["Kostnad for aktiv økt","Kostnad for siste økt"],"sv":["Pågående sessionskostnad","Senaste sessionskostnad"],"de":["Aktuelle Sitzungskosten","Letzte Sitzungskosten"],"es":["Coste de sesión activa","Coste de última sesión"]})){
  MC_TEXT[locale]["Active session cost"]=labels[0];
  MC_TEXT[locale]["Last session cost"]=labels[1];
}
for(const [locale,labels] of Object.entries({"nl":["Laadkosten vandaag","Laadkosten deze maand","Laadkosten dit jaar","Gemiddelde laadprijs vandaag","Gemiddelde laadprijs deze maand","Gemiddelde laadprijs dit jaar","Gemiddelde laadprijs","Gedeeltelijke dekking","Dagen gecontroleerd"],"fr":["Coût de recharge aujourd’hui","Coût de recharge ce mois","Coût de recharge cette année","Prix moyen de recharge aujourd’hui","Prix moyen de recharge ce mois","Prix moyen de recharge cette année","Prix moyen de recharge","Couverture partielle","Jours vérifiés"],"da":["Ladeomkostninger i dag","Ladeomkostninger denne måned","Ladeomkostninger i år","Gennemsnitlig ladepris i dag","Gennemsnitlig ladepris denne måned","Gennemsnitlig ladepris i år","Gennemsnitlig ladepris","Delvis dækning","Kontrollerede dage"],"nb":["Ladekostnad i dag","Ladekostnad denne måneden","Ladekostnad i år","Gjennomsnittlig ladepris i dag","Gjennomsnittlig ladepris denne måneden","Gjennomsnittlig ladepris i år","Gjennomsnittlig ladepris","Delvis dekning","Kontrollerte dager"],"sv":["Laddkostnad i dag","Laddkostnad denna månad","Laddkostnad i år","Genomsnittligt laddpris i dag","Genomsnittligt laddpris denna månad","Genomsnittligt laddpris i år","Genomsnittligt laddpris","Delvis täckning","Kontrollerade dagar"],"de":["Ladekosten heute","Ladekosten diesen Monat","Ladekosten dieses Jahr","Durchschnittlicher Ladepreis heute","Durchschnittlicher Ladepreis diesen Monat","Durchschnittlicher Ladepreis dieses Jahr","Durchschnittlicher Ladepreis","Teilweise Abdeckung","Geprüfte Tage"],"es":["Coste de carga hoy","Coste de carga este mes","Coste de carga este año","Precio medio de carga hoy","Precio medio de carga este mes","Precio medio de carga este año","Precio medio de carga","Cobertura parcial","Días comprobados"]})){
  for(const [i,key] of ["Charging cost today","Charging cost this month","Charging cost this year","Average charging price today","Average charging price this month","Average charging price this year","Average charging price","Partial coverage","Days checked"].entries())MC_TEXT[locale][key]=labels[i];
}
for(const [locale,label] of Object.entries({"nl":"Indicatieve laadkosten","fr":"Coût de recharge indicatif","da":"Indikative ladeomkostninger","nb":"Indikativ ladekostnad","sv":"Indikativ laddkostnad","de":"Indikative Ladekosten","es":"Coste de carga indicativo"}))MC_TEXT[locale]["Indicative charging cost"]=label;
for(const [locale,label] of Object.entries({"nl":"Laadkosten","fr":"Coûts de recharge","da":"Ladeomkostninger","nb":"Ladekostnader","sv":"Laddkostnader","de":"Ladekosten","es":"Costes de carga"}))MC_TEXT[locale]["Charging costs"]=label;
for(const [locale,labels] of Object.entries({
  nl:["Vaste toewijzing","Vast toewijzen","Aansluiting bevestigen","Gedeelde laadpaal","Vaste voertuigtoewijzing","Gebruik vaste toewijzing alleen als deze laadpaal voor deze wagen is gereserveerd. Wijzig eerst de toewijzing voor andere wagens."],
  fr:["Affectation fixe","Utiliser une affectation fixe","Exiger la confirmation","Borne partagée","Véhicule affecté en permanence","Réservez cette borne à ce véhicule. Modifiez l’affectation avant de brancher un autre véhicule."],
  de:["Feste Zuordnung","Fest zuordnen","Anschluss bestätigen","Geteilte Ladestation","Feste Fahrzeugzuordnung","Nur für dieses Fahrzeug reservierte Ladestationen fest zuordnen. Vor einem anderen Fahrzeug die Zuordnung ändern."],
  es:["Asignación fija","Usar asignación fija","Confirmar conexión","Cargador compartido","Vehículo fijo","Reserve este cargador para este vehículo. Cambie la asignación antes de conectar otro vehículo."],
  da:["Fast tildeling","Brug fast tildeling","Kræv bekræftelse","Delt lader","Fast køretøj","Reserver laderen til dette køretøj. Skift tildeling før et andet køretøj tilsluttes."],
  nb:["Fast tildeling","Bruk fast tildeling","Krev bekreftelse","Delt lader","Fast kjøretøy","Reserver laderen for dette kjøretøyet. Endre tildelingen før et annet kjøretøy kobles til."],
  sv:["Fast tilldelning","Använd fast tilldelning","Kräv bekräftelse","Delad laddare","Fast fordon","Reservera laddaren för detta fordon. Ändra tilldelningen innan ett annat fordon ansluts."]
})){
  ["Fixed assignment","Use fixed assignment","Require plug confirmation","Shared charger","Fixed vehicle assignment","Use fixed assignment only when this charger is reserved for this vehicle. Other vehicles require changing the assignment first."].forEach((key,i)=>MC_TEXT[locale][key]=labels[i]);
}
for(const [locale,labels] of Object.entries({nl:["Rust","Probleem"],fr:["En attente","Problème"],da:["I ro","Problem"],nb:["Inaktiv","Problem"],sv:["Vilande","Problem"],de:["Ruhezustand","Problem"],es:["En reposo","Problema"]})){
  MC_TEXT[locale]["Idle"]=labels[0];MC_TEXT[locale]["Problem"]=labels[1];
}
for(const [locale,label] of Object.entries({nl:"Enkel schatting op nominaal vermogen",fr:"Estimation sur puissance nominale uniquement",da:"Kun estimat ved nominel effekt",nb:"Kun estimat ved nominell effekt",sv:"Endast uppskattning med nominell effekt",de:"Nur Schätzung anhand der Nennleistung",es:"Estimación solo con potencia nominal"}))MC_TEXT[locale]["Nominal power estimate only"]=label;
for(const [locale,label] of Object.entries({nl:"Aangenomen minimum planningsvermogen",fr:"Puissance minimale de planification supposée",da:"Antaget minimal planlægningseffekt",nb:"Antatt minste planleggingseffekt",sv:"Antagen lägsta planeringseffekt",de:"Angenommene Mindestplanungsleistung",es:"Potencia mínima de planificación supuesta"}))MC_TEXT[locale]["Assumed minimum planning power"]=label;
for(const [locale,label] of Object.entries({nl:"Deadlineherstel · hogere geverifieerde stroom, werkelijk vermogen kan afwijken",fr:"Rattrapage de l’échéance · consigne vérifiée supérieure, puissance réelle variable",da:"Fristgenopretning · højere verificeret strøm, faktisk effekt kan afvige",nb:"Fristinnhenting · høyere verifisert strøm, faktisk effekt kan avvike",sv:"Återhämtning inför tidsgräns · högre verifierad ström, faktisk effekt kan avvika",de:"Terminaufholung · höherer geprüfter Sollwert, tatsächliche Leistung kann abweichen",es:"Recuperación del plazo · consigna superior verificada, potencia real variable"}))MC_TEXT[locale]["Deadline recovery · higher verified setpoint, actual draw may differ"]=label;
for(const [locale,label] of Object.entries({nl:"Conservatief plan · beschikbare boost",fr:"Plan prudent · puissance supplémentaire disponible",da:"Konservativ plan · tilgængeligt boost",nb:"Konservativ plan · tilgjengelig boost",sv:"Konservativ plan · tillgänglig ökning",de:"Konservativer Plan · verfügbare Mehrleistung",es:"Plan conservador · potencia adicional disponible"}))MC_TEXT[locale]["Conservative plan · available boost"]=label;
// Native setup and observed-session labels reuse the existing card locale map.
for(const [locale,terms] of Object.entries({"nl":{"Review charger setup":"Laadpaalconfiguratie","Save charger setup":"Configuratie opslaan","Discover native sources":"Native bronnen zoeken","Native device current range":"Stroomgebied apparaat","Configured current range":"Ingesteld stroomgebied","Effective current range":"Effectief stroomgebied","Observed charging now":"Laden gemeten","Observed charging run":"Gemeten laadsessie","Earlier observed runs":"Eerdere gemeten sessies","Power-derived energy":"Energie uit vermogen","Average power":"Gemiddeld vermogen","Peak power":"Piekvermogen","Estimated energy cost":"Geschatte energiekosten","Verified energy cost":"Bevestigde energiekosten","Electrical limits & optional sources":"Elektrische limieten en optionele bronnen","Stop charging with the current owner before changing activation":"Stop het laden via de huidige eigenaar vóór activering","Incomplete start/end or source coverage · observed portion only":"Onvolledig begin/einde of brongegevens · alleen gemeten deel","Save not confirmed; refresh and retry":"Opslaan niet bevestigd; vernieuw en probeer opnieuw","suggestions":"voorstellen"},"fr":{"Review charger setup":"Configuration de la borne","Save charger setup":"Enregistrer la configuration","Discover native sources":"Détecter les sources natives","Native device current range":"Plage native de courant","Configured current range":"Plage de courant configurée","Effective current range":"Plage effective de courant","Observed charging now":"Charge observée en cours","Observed charging run":"Charge observée","Earlier observed runs":"Charges précédentes observées","Power-derived energy":"Énergie déduite de la puissance","Average power":"Puissance moyenne","Peak power":"Puissance de pointe","Estimated energy cost":"Coût énergétique estimé","Verified energy cost":"Coût énergétique confirmé","Electrical limits & optional sources":"Limites électriques et sources facultatives","Stop charging with the current owner before changing activation":"Arrêtez la charge via le contrôleur actuel avant activation","Incomplete start/end or source coverage · observed portion only":"Début/fin ou données incomplets · portion observée uniquement","Save not confirmed; refresh and retry":"Enregistrement non confirmé ; actualisez et réessayez","suggestions":"suggestions"},"de":{"Review charger setup":"Ladepunkt konfigurieren","Save charger setup":"Konfiguration speichern","Discover native sources":"Native Quellen suchen","Native device current range":"Nativer Strombereich","Configured current range":"Konfigurierter Strombereich","Effective current range":"Effektiver Strombereich","Observed charging now":"Aktuell beobachtete Ladung","Observed charging run":"Beobachteter Ladevorgang","Earlier observed runs":"Frühere beobachtete Vorgänge","Power-derived energy":"Energie aus Leistung","Average power":"Durchschnittsleistung","Peak power":"Spitzenleistung","Estimated energy cost":"Geschätzte Energiekosten","Verified energy cost":"Bestätigte Energiekosten","Electrical limits & optional sources":"Elektrische Grenzen und optionale Quellen","Stop charging with the current owner before changing activation":"Ladevorgang über den aktuellen Besitzer vor Aktivierung stoppen","Incomplete start/end or source coverage · observed portion only":"Start/Ende oder Quellen unvollständig · nur beobachteter Abschnitt","Save not confirmed; refresh and retry":"Speichern nicht bestätigt; aktualisieren und erneut versuchen","suggestions":"Vorschläge"},"es":{"Review charger setup":"Configurar cargador","Save charger setup":"Guardar configuración","Discover native sources":"Buscar fuentes nativas","Native device current range":"Rango de corriente nativo","Configured current range":"Rango de corriente configurado","Effective current range":"Rango de corriente efectivo","Observed charging now":"Carga observada en curso","Observed charging run":"Carga observada","Earlier observed runs":"Cargas observadas anteriores","Power-derived energy":"Energía derivada de potencia","Average power":"Potencia media","Peak power":"Potencia máxima","Estimated energy cost":"Coste energético estimado","Verified energy cost":"Coste energético confirmado","Electrical limits & optional sources":"Límites eléctricos y fuentes opcionales","Stop charging with the current owner before changing activation":"Detenga la carga con el controlador actual antes de activar","Incomplete start/end or source coverage · observed portion only":"Inicio/fin o datos incompletos · solo tramo observado","Save not confirmed; refresh and retry":"Guardado no confirmado; actualice e inténtelo de nuevo","suggestions":"sugerencias"},"da":{"Review charger setup":"Konfigurer lader","Save charger setup":"Gem konfiguration","Discover native sources":"Find native kilder","Native device current range":"Enhedens strømområde","Configured current range":"Konfigureret strømområde","Effective current range":"Effektivt strømområde","Observed charging now":"Observeret opladning nu","Observed charging run":"Observeret opladning","Earlier observed runs":"Tidligere observerede opladninger","Power-derived energy":"Energi ud fra effekt","Average power":"Gennemsnitseffekt","Peak power":"Spidseffekt","Estimated energy cost":"Estimeret energiomkostning","Verified energy cost":"Bekræftet energiomkostning","Electrical limits & optional sources":"Elektriske grænser og valgfrie kilder","Stop charging with the current owner before changing activation":"Stop opladning via nuværende ejer før aktivering","Incomplete start/end or source coverage · observed portion only":"Ufuldstændig start/slut eller kildedata · kun observeret del","Save not confirmed; refresh and retry":"Lagring ikke bekræftet; opdater og prøv igen","suggestions":"forslag"},"nb":{"Review charger setup":"Konfigurer lader","Save charger setup":"Lagre konfigurasjon","Discover native sources":"Finn native kilder","Native device current range":"Enhetens strømområde","Configured current range":"Konfigurert strømområde","Effective current range":"Effektivt strømområde","Observed charging now":"Observert lading nå","Observed charging run":"Observert lading","Earlier observed runs":"Tidligere observerte ladinger","Power-derived energy":"Energi fra effekt","Average power":"Gjennomsnittlig effekt","Peak power":"Toppeffekt","Estimated energy cost":"Estimert energikostnad","Verified energy cost":"Bekreftet energikostnad","Electrical limits & optional sources":"Elektriske grenser og valgfrie kilder","Stop charging with the current owner before changing activation":"Stopp lading via nåværende eier før aktivering","Incomplete start/end or source coverage · observed portion only":"Ufullstendig start/slutt eller kildedata · bare observert del","Save not confirmed; refresh and retry":"Lagring ikke bekreftet; oppdater og prøv igjen","suggestions":"forslag"},"sv":{"Review charger setup":"Konfigurera laddare","Save charger setup":"Spara konfiguration","Discover native sources":"Hitta inbyggda källor","Native device current range":"Enhetens strömområde","Configured current range":"Konfigurerat strömområde","Effective current range":"Effektivt strömområde","Observed charging now":"Observerad laddning nu","Observed charging run":"Observerad laddning","Earlier observed runs":"Tidigare observerade laddningar","Power-derived energy":"Energi från effekt","Average power":"Medeleffekt","Peak power":"Toppeffekt","Estimated energy cost":"Beräknad energikostnad","Verified energy cost":"Bekräftad energikostnad","Electrical limits & optional sources":"Elektriska gränser och valfria källor","Stop charging with the current owner before changing activation":"Stoppa laddning via nuvarande ägare före aktivering","Incomplete start/end or source coverage · observed portion only":"Ofullständig start/slut eller källdata · endast observerad del","Save not confirmed; refresh and retry":"Sparande inte bekräftat; uppdatera och försök igen","suggestions":"förslag"}}))
  Object.assign(MC_TEXT[locale],terms);

// One Asset-side chooser; all writes still target the Charger-owned Config Entry.
for(const [locale,terms] of Object.entries({
  nl:{"Assign charger":"Laadpaal toewijzen","Change charger":"Laadpaal wijzigen","Select charger":"Kies laadpaal","Assign selected charger":"Laadpaal toewijzen","Unassign charger":"Laadpaal loskoppelen","No free charger":"Geen vrije laadpaal","Close assignment":"Sluiten","Idle-only reassignment. Stop charging separately before moving a vehicle.":"Alleen bij stilstand. Stop het laden apart vóór de overdracht."},
  fr:{"Assign charger":"Attribuer une borne","Change charger":"Changer de borne","Select charger":"Choisir une borne","Assign selected charger":"Attribuer cette borne","Unassign charger":"Désattribuer la borne","No free charger":"Aucune borne libre","Close assignment":"Fermer","Idle-only reassignment. Stop charging separately before moving a vehicle.":"Uniquement à l'arrêt. Arrêtez la recharge avant de déplacer un véhicule."},
  da:{"Assign charger":"Tildel lader","Change charger":"Skift lader","Select charger":"Vælg lader","Assign selected charger":"Tildel valgt lader","Unassign charger":"Fjern tilknytning","No free charger":"Ingen ledig lader","Close assignment":"Luk","Idle-only reassignment. Stop charging separately before moving a vehicle.":"Kun ved stilstand. Stop opladning før flytning af køretøjet."},
  nb:{"Assign charger":"Tildel lader","Change charger":"Bytt lader","Select charger":"Velg lader","Assign selected charger":"Tildel valgt lader","Unassign charger":"Fjern tilordning","No free charger":"Ingen ledig lader","Close assignment":"Lukk","Idle-only reassignment. Stop charging separately before moving a vehicle.":"Bare når laderne er stoppet. Stopp lading før flytting."},
  sv:{"Assign charger":"Tilldela laddare","Change charger":"Byt laddare","Select charger":"Välj laddare","Assign selected charger":"Tilldela vald laddare","Unassign charger":"Ta bort tilldelning","No free charger":"Ingen ledig laddare","Close assignment":"Stäng","Idle-only reassignment. Stop charging separately before moving a vehicle.":"Endast i viloläge. Stoppa laddning före flytt."},
  de:{"Assign charger":"Ladepunkt zuweisen","Change charger":"Ladepunkt wechseln","Select charger":"Ladepunkt auswählen","Assign selected charger":"Ladepunkt zuweisen","Unassign charger":"Zuweisung aufheben","No free charger":"Kein freier Ladepunkt","Close assignment":"Schließen","Idle-only reassignment. Stop charging separately before moving a vehicle.":"Nur im Stillstand. Laden vor dem Wechsel separat stoppen."},
  es:{"Assign charger":"Asignar cargador","Change charger":"Cambiar cargador","Select charger":"Elegir cargador","Assign selected charger":"Asignar cargador elegido","Unassign charger":"Quitar asignación","No free charger":"No hay cargadores libres","Close assignment":"Cerrar","Idle-only reassignment. Stop charging separately before moving a vehicle.":"Solo en reposo. Detenga la carga antes de cambiar el vehículo."}
}))Object.assign(MC_TEXT[locale],terms);
for(const [locale,terms] of Object.entries({
  nl:{"Stop charging before changing charger":"Stop eerst met laden voordat je van laadpaal wisselt","Settings changed; refresh and retry":"Instellingen gewijzigd; vernieuw en probeer opnieuw"},
  fr:{"Stop charging before changing charger":"Arrêtez la charge avant de changer de borne","Settings changed; refresh and retry":"Paramètres modifiés ; actualisez et réessayez"},
  da:{"Stop charging before changing charger":"Stop opladning før skift af lader","Settings changed; refresh and retry":"Indstillinger ændret; opdater og prøv igen"},
  nb:{"Stop charging before changing charger":"Stopp lading før bytte av lader","Settings changed; refresh and retry":"Innstillinger endret; oppdater og prøv igjen"},
  sv:{"Stop charging before changing charger":"Stoppa laddning innan du byter laddare","Settings changed; refresh and retry":"Inställningarna har ändrats; uppdatera och försök igen"},
  de:{"Stop charging before changing charger":"Laden vor dem Ladepunktwechsel stoppen","Settings changed; refresh and retry":"Einstellungen geändert; aktualisieren und erneut versuchen"},
  es:{"Stop charging before changing charger":"Detenga la carga antes de cambiar de cargador","Settings changed; refresh and retry":"La configuración cambió; actualice e inténtelo de nuevo"}
}))Object.assign(MC_TEXT[locale],terms);
for(const [locale,translation] of Object.entries({"nl":"Wijs eerst het andere voertuig af","fr":"Désattribuez d'abord l'autre véhicule","da":"Fjern først det andet køretøjs tilknytning","nb":"Fjern tilordningen for det andre kjøretøyet først","sv":"Ta först bort det andra fordonets tilldelning","de":"Zuerst die Zuweisung des anderen Fahrzeugs aufheben","es":"Quite primero la asignación del otro vehículo"}))
  MC_TEXT[locale]["Unassign the other vehicle first"]=translation;
const keysForMinimalCharger=["Start unavailable","External charging controller","Verify charger safety","Connection not verified","Power measurement missing","Charger control missing","Select Force Charge","Control state unverified","Previous command unresolved","Charger unavailable"];
for(const [locale,labels] of Object.entries({"nl":["Start niet beschikbaar","Externe laadsturing actief","Controleer eerst de veiligheid van de laadpaal","Aansluiting niet bevestigd","Vermogensmeting ontbreekt","Laadsturing ontbreekt","Selecteer Force Charge","Controlestatus onbekend","Vorige opdracht onbeslist","Laadpaal niet beschikbaar"],"fr":["Démarrage indisponible","Contrôleur de charge externe","Vérifier la sécurité de la borne","Connexion non vérifiée","Mesure de puissance absente","Commande de borne absente","Choisir Force Charge","État de commande non vérifié","Commande précédente non résolue","Borne indisponible"],"da":["Start ikke tilgængelig","Ekstern ladestyring","Kontroller laderens sikkerhed","Forbindelse ikke bekræftet","Effektmåling mangler","Ladestyring mangler","Vælg Force Charge","Styringstilstand ukendt","Tidligere kommando uafklaret","Lader utilgængelig"],"nb":["Start ikke tilgjengelig","Ekstern ladekontroll","Bekreft laderens sikkerhet","Tilkobling ikke bekreftet","Effektmåling mangler","Ladekontroll mangler","Velg Force Charge","Kontrollstatus ubekreftet","Forrige kommando uavklart","Lader utilgjengelig"],"sv":["Start ej tillgänglig","Extern laddstyrning","Verifiera laddarens säkerhet","Anslutning ej bekräftad","Effektmätning saknas","Laddstyrning saknas","Välj Force Charge","Styrstatus ej verifierad","Föregående kommando olöst","Laddare otillgänglig"],"de":["Start nicht verfügbar","Externe Ladesteuerung","Sicherheit des Ladepunkts prüfen","Verbindung nicht bestätigt","Leistungsmessung fehlt","Ladesteuerung fehlt","Force Charge auswählen","Steuerstatus ungeprüft","Vorheriger Befehl ungeklärt","Ladepunkt nicht verfügbar"],"es":["Inicio no disponible","Control de carga externo","Verifique la seguridad del cargador","Conexión no verificada","Falta medición de potencia","Falta control del cargador","Seleccione Force Charge","Estado de control no verificado","Comando anterior sin resolver","Cargador no disponible"]}))
  keysForMinimalCharger.forEach((key,i)=>{MC_TEXT[locale][key]=labels[i];});
for(const [locale,terms] of Object.entries({"nl":["Indicatieve variabele energiekosten","Schatting op basis van gemeten vermogen, geen factuur"],"fr":["Coût énergétique variable indicatif","Estimation fondée sur la puissance mesurée, pas une facture"],"de":["Geschätzte variable Energiekosten","Aus Messleistung berechnete Schätzung, keine Rechnung"],"es":["Coste variable de energía estimado","Estimación de potencia medida, no es una factura"],"da":["Anslået variabel energiomkostning","Estimat fra målt effekt, ikke en faktura"],"nb":["Anslått variabel energikostnad","Estimat fra målt effekt, ikke en faktura"],"sv":["Beräknad rörlig energikostnad","Uppskattning från uppmätt effekt, inte en faktura"]})){
  MC_TEXT[locale]["Indicative variable energy cost"]=terms[0];
  MC_TEXT[locale]["Power-derived estimate, not a bill"]=terms[1];
}
for(const [locale,label] of Object.entries({
  nl:"Verschillende energiebases; de prijsberekening vervangt de meterstand niet.",
  fr:"Bases énergétiques différentes ; la valorisation ne remplace pas le compteur.",
  de:"Unterschiedliche Energiegrundlagen; die Bewertung ersetzt den Zählerwert nicht.",
  es:"Bases energéticas diferentes; la valoración no sustituye la lectura del contador.",
  da:"Forskelligt energigrundlag; prisberegningen erstatter ikke måleraflæsningen.",
  nb:"Ulikt energigrunnlag; prisberegningen erstatter ikke måleravlesningen.",
  sv:"Olika energiunderlag; prisberäkningen ersätter inte mätarvärdet."
}))MC_TEXT[locale]["Different energy bases; valuation does not replace meter evidence."]=label;
for(const [locale,terms] of Object.entries({
  nl:["Verbruik","Laadkosten","Uurdekking wijkt af van het periodetotaal; alleen gekwalificeerde uurgegevens worden getoond."],
  fr:["Consommation","Coût de recharge","La couverture horaire diffère du total de la période ; seules les données horaires qualifiées sont affichées."],
  de:["Verbrauch","Ladekosten","Die Stundenabdeckung weicht von der Periodensumme ab; nur qualifizierte Stundendaten werden angezeigt."],
  es:["Consumo","Coste de carga","La cobertura horaria difiere del total del período; solo se muestran datos horarios cualificados."],
  da:["Forbrug","Ladeomkostninger","Timedækningen afviger fra periodetotalen; kun kvalificerede timedata vises."],
  nb:["Forbruk","Ladekostnad","Timedekningen avviker fra periodetotalen; bare kvalifiserte timedata vises."],
  sv:["Förbrukning","Laddkostnad","Timtäckningen avviker från periodtotalen; endast kvalificerade timdata visas."]
})){
  MC_TEXT[locale]["Consumption"]=terms[0];
  MC_TEXT[locale]["Charging cost"]=terms[1];
  MC_TEXT[locale]["Hourly coverage differs from the period total; only qualified hourly evidence is shown."]=terms[2];
}
for(const [locale,labels] of Object.entries({nl:["Gemiddelde uit energiemeter","Gemeten gemiddelden · aanvaarde/voorgestelde setpoints · afzonderlijke prijsschaal"],fr:["Moyenne issue du compteur","Moyennes mesurées · consignes acceptées/proposées · échelle de prix distincte"],de:["Zählerbasierter Mittelwert","Gemessene Mittelwerte · akzeptierte/vorgeschlagene Sollwerte · separate Preisskala"],es:["Media del contador","Medias medidas · consignas aceptadas/propuestas · escala de precios independiente"],da:["Målerbaseret gennemsnit","Målte gennemsnit · accepterede/foreslåede setpunkter · særskilt prisskala"],nb:["Målerbasert gjennomsnitt","Målte gjennomsnitt · aksepterte/foreslåtte settpunkter · separat prisskala"],sv:["Mätarbaserat medelvärde","Uppmätta medelvärden · accepterade/föreslagna börvärden · separat prisskala"]})){
  MC_TEXT[locale]["Meter-derived average"]=labels[0];
  MC_TEXT[locale]["Measured averages · accepted/proposed setpoints · independently scaled price"]=labels[1];
}
for(const [locale,labels] of Object.entries({
  nl:["Gemeten gemiddelden · bevestigde limieten · voorgestelde schattingen","Gepland toont het verwachte vermogen of de bevestigde laadlimiet, niet het gemeten vermogen."],
  fr:["Moyennes mesurées · limites confirmées · estimations proposées","La courbe prévue indique la puissance attendue ou la limite de charge confirmée, pas la puissance mesurée."],
  de:["Gemessene Mittelwerte · bestätigte Grenzen · vorgeschlagene Schätzwerte","Geplant zeigt die erwartete Leistung oder die bestätigte Ladegrenze, nicht die gemessene Leistung."],
  es:["Medias medidas · límites confirmados · estimaciones propuestas","Lo planificado muestra la potencia prevista o el límite de carga confirmado, no la potencia medida."],
  da:["Målte gennemsnit · bekræftede grænser · foreslåede estimater","Planlagt viser forventet effekt eller den bekræftede ladegrænse, ikke målt effekt."],
  nb:["Målte gjennomsnitt · bekreftede grenser · foreslåtte estimater","Planlagt viser forventet effekt eller bekreftet ladegrense, ikke målt effekt."],
  sv:["Uppmätta medelvärden · bekräftade gränser · föreslagna uppskattningar","Planerat visar förväntad effekt eller bekräftad laddgräns, inte uppmätt effekt."]
})){
  MC_TEXT[locale]["Measured averages · confirmed ceilings · proposed estimates"]=labels[0];
  MC_TEXT[locale]["Planned shows expected draw or the confirmed charging limit, not measured power."]=labels[1];
}
for(const [locale,label] of Object.entries({nl:"Gerecupereerde meterenergie",fr:"Énergie récupérée du compteur",de:"Wiederhergestellte Zählerenergie",es:"Energía recuperada del contador",da:"Gendannet målerenergi",nb:"Gjenopprettet målerenergi",sv:"Återskapad mätarenergi"}))
  MC_TEXT[locale]["Recovered meter energy"]=label;
for(const [locale,labels] of Object.entries({"nl":["Variabel referentietarief","Spotprijs"],"fr":["Prix de référence variable","Prix spot"],"de":["Variabler Referenzpreis","Spotpreis"],"es":["Precio variable de referencia","Precio spot"],"da":["Variabel referencepris","Spotpris"],"nb":["Variabel referansepris","Spotpris"],"sv":["Rörligt referenspris","Spotpris"]})){
  MC_TEXT[locale]["Variable reference price"]=labels[0];
  MC_TEXT[locale]["Spot price"]=labels[1];
}
for(const [locale,b] of Object.entries({
  nl:["Conservatieve bovengrens budget","Budget resterend (conservatief)","Budgetvoortgang"],
  fr:["Plafond prudent du budget","Budget restant (prudent)","Suivi du budget"],
  da:["Konservativ budgetgrænse","Resterende budget (konservativt)","Budgetforbrug"],
  nb:["Konservativ budsjettgrense","Resterende budsjett (konservativt)","Budsjettfremdrift"],
  sv:["Konservativ budgetgräns","Återstående budget (konservativt)","Budgetförbrukning"],
  de:["Konservative Budgetobergrenze","Restbudget (konservativ)","Budgetfortschritt"],
  es:["Límite superior conservador","Presupuesto restante (prudente)","Progreso del presupuesto"]
})){
  for(const [i,key] of ["Conservative budget upper bound",
     "Budget remaining (conservative)","Budget progress"].entries())
    MC_TEXT[locale][key]=b[i];
}
for(const [locale,b] of Object.entries({
  nl:["Laadpatroon","Flexibele goedkoopste kwartieren","Eén aaneengesloten laadsessie",
      "Aaneengesloten laden en prijsstrategie"],
  fr:["Mode de recharge","Créneaux les moins chers","Une recharge continue",
      "Continuité et stratégie tarifaire"],
  da:["Lademønster","Billigste fleksible kvarter","Én sammenhængende opladning",
      "Kontinuitet og prisstrategi"],
  nb:["Lademønster","Billigste fleksible kvarter","Én sammenhengende lading",
      "Kontinuitet og prisstrategi"],
  sv:["Laddmönster","Billigaste flexibla kvartarna","En sammanhängande laddning",
      "Kontinuitet och prisstrategi"],
  de:["Lademuster","Flexible günstigste Viertelstunden","Ein durchgehender Ladevorgang",
      "Kontinuität und Preisstrategie"],
  es:["Patrón de carga","Intervalos flexibles más baratos","Una carga continua",
      "Continuidad y estrategia de precio"]
})){
  for(const [i,key] of ["Charging pattern","Flexible cheapest quarters",
    "One continuous charge","Continuity and price strategy"].entries())
    MC_TEXT[locale][key]=b[i];
}
for(const [locale,b] of Object.entries({
  nl:["Minimum laden vóór prijsgrens","Prijsplafond per kWh",
      "Onmiddellijk laden bij lage prijs","Onmiddellijk laden bij lage SoC",
      "Opportunistisch percentage","Prijsvaluta","Kies eerst de valuta",
      "Stel valuta in","Vroegste start instellen","Opportunistisch laden",
      "Type 1 — fractie van prijsplafond","Type 2 — prijs volgende dag"],
  fr:["Minimum avant le plafond","Plafond de prix par kWh",
      "Seuil de prix bas immédiat","Seuil batterie faible immédiat",
      "Pourcentage opportuniste","Devise tarifaire","Choisir d'abord la devise",
      "Choisir la devise","Définir le début le plus tôt","Charge opportuniste",
      "Type 1 — fraction du plafond","Type 2 — prix de demain"],
  de:["Mindestladung vor Preislimit","Preislimit pro kWh",
      "Sofortladen bei Niedrigpreis","Sofortladen bei niedrigem Akkustand",
      "Opportunistischer Prozentsatz","Preiswährung","Zuerst Währung wählen",
      "Währung einstellen","Frühester Start","Opportunistisches Laden",
      "Typ 1 — Preislimitanteil","Typ 2 — morgiger Preis"]
})){
  for(const [i,key] of ["Minimum charge before price limits","Price ceiling per kWh",
    "Immediate low-price threshold","Immediate low-SoC threshold",
    "Opportunistic percentage","Price currency",
    "Choose currency before price limits","Set price currency",
    "Set earliest start","Opportunistic charging",
    "Type 1 — cap fraction","Type 2 — tomorrow price"].entries())
    MC_TEXT[locale][key]=b[i];
}
for(const [locale,words] of Object.entries({"nl":["SoC behouden tot vertrektijd","Laaddoel afgesloten","Eerdere voortgang onbekend"],"fr":["Maintenir la charge jusqu'au départ","Objectif de charge clôturé","Progression précédente inconnue"],"da":["Bevar ladestand indtil afgang","Lademål afsluttet","Tidligere fremskridt ukendt"],"nb":["Behold ladenivå til avreise","Lademål avsluttet","Tidligere fremdrift ukjent"],"sv":["Behåll laddnivå till avresa","Laddmål avslutat","Tidigare förlopp okänt"],"de":["Ladestand bis Abfahrt halten","Ladeziel abgeschlossen","Bisheriger Fortschritt unbekannt"],"es":["Mantener carga hasta la salida","Objetivo de carga cerrado","Progreso anterior desconocido"]})){
  ["Maintain SoC until Ready By","Charging goal closed","Previous progress unknown"].forEach((key,index)=>{MC_TEXT[locale][key]=words[index];});
}
const MC_NOVICE_UX_WORDS=["All charging · Power & price","Shaded planned · outlined accepted · solid measured · price line","Power","Price unavailable","reference price, not an invoice","Price intervals incomplete; missing periods are not zero","Still planned","charger","chargers","Charging per vehicle and charger","No qualified physical or planned power in this period","Set charging goal","I want to charge to","Battery target (%)","Extra energy (kWh)","Charging time (minutes)","Charging budget (€)","Amount","Save charging goal","Indicative energy budget, not a guaranteed electricity bill","Schedule charging","Hide charging schedule","When should the vehicle be ready?","Set one-time or daily Ready By","Add guest or vehicle","Charging pattern","Price ceiling per kWh","Next charge","Shortfall","Measured power is attributed to this charger; vehicle may be unknown","No qualified timeline"];
for(const [locale,translations] of Object.entries({"nl":["Totaal laden · Vermogen en prijs","Transparant gepland · omlijnd bevestigd · gevuld gemeten · prijslijn","Vermogen","Prijs niet beschikbaar","referentieprijs, geen factuur","Prijsperioden onvolledig; ontbrekende waarden zijn niet nul","Nog gepland","laadpaal","laadpalen","Laden per voertuig en laadpaal","Geen bevestigd gemeten of gepland vermogen in deze periode","Laaddoel instellen","Ik wil laden tot","Batterijdoel (%)","Extra energie (kWh)","Laadduur (minuten)","Laadbudget (€)","Hoeveelheid","Laaddoel opslaan","Indicatief energiebudget, geen gegarandeerde stroomfactuur","Laadtijden instellen","Laadtijden verbergen","Wanneer moet het voertuig klaar zijn?","Eenmalig of dagelijks gereed instellen","Gast of voertuig toevoegen","Laadpatroon","Maximumprijs per kWh","Volgende laadbeurt","Tekort","Gemeten vermogen hoort bij deze laadpaal; voertuig kan onbekend zijn","Geen bevestigde tijdlijn"],"fr":["Recharge totale · Puissance et prix","Prévu en transparence · accepté en contour · mesuré en plein · courbe de prix","Puissance","Prix indisponible","prix indicatif, pas une facture","Créneaux de prix incomplets ; absence ne signifie pas zéro","Encore prévu","borne","bornes","Recharge par véhicule et borne","Aucune puissance mesurée ou planifiée vérifiée pour cette période","Définir l'objectif de charge","Je veux charger jusqu'à","Batterie cible (%)","Énergie supplémentaire (kWh)","Durée de charge (minutes)","Budget de charge (€)","Quantité","Enregistrer l'objectif","Budget énergétique indicatif, pas une facture garantie","Programmer la charge","Masquer le calendrier","Quand le véhicule doit-il être prêt ?","Définir une échéance unique ou quotidienne","Ajouter un invité ou véhicule","Mode de charge","Prix maximal par kWh","Prochaine charge","Manque","Puissance mesurée attribuée à la borne ; véhicule éventuellement inconnu","Aucune chronologie qualifiée"],"de":["Gesamtladen · Leistung und Preis","Schattiert geplant · umrandet bestätigt · voll gemessen · Preislinie","Leistung","Preis nicht verfügbar","Referenzpreis, keine Rechnung","Preisintervalle unvollständig; fehlende Werte sind nicht null","Noch geplant","Ladepunkt","Ladepunkte","Laden nach Fahrzeug und Ladepunkt","Keine bestätigte Ladeleistung oder Planung in diesem Zeitraum","Ladeziel festlegen","Ich möchte laden bis","Batterieziel (%)","Zusätzliche Energie (kWh)","Ladedauer (Minuten)","Ladebudget (€)","Menge","Ladeziel speichern","Unverbindliches Energiebudget, keine garantierte Stromrechnung","Ladezeiten planen","Ladezeiten ausblenden","Wann soll das Fahrzeug bereit sein?","Einmalige oder tägliche Zielzeit","Gast oder Fahrzeug hinzufügen","Lademuster","Höchstpreis pro kWh","Nächste Ladung","Fehlmenge","Messleistung gehört zum Ladepunkt; Fahrzeug kann unbekannt sein","Keine qualifizierte Zeitachse"],"es":["Carga total · Potencia y precio","Sombreado planificado · contorno aceptado · sólido medido · línea de precio","Potencia","Precio no disponible","precio de referencia, no una factura","Intervalos de precio incompletos; lo desconocido no es cero","Aún previsto","cargador","cargadores","Carga por vehículo y cargador","No hay potencia medida ni planificada verificada en este período","Definir objetivo de carga","Quiero cargar hasta","Objetivo batería (%)","Energía extra (kWh)","Tiempo de carga (minutos)","Presupuesto de carga (€)","Cantidad","Guardar objetivo de carga","Presupuesto energético orientativo, no una factura garantizada","Programar carga","Ocultar horarios","¿Cuándo debe estar listo el vehículo?","Definir hora única o diaria","Añadir invitado o vehículo","Patrón de carga","Precio máximo por kWh","Siguiente carga","Déficit","La potencia medida corresponde al cargador; el vehículo puede ser desconocido","No hay cronología verificada"],"da":["Samlet opladning · Effekt og pris","Skygget planlagt · omridset godkendt · udfyldt målt · prislinje","Effekt","Pris utilgængelig","referencepris, ikke en faktura","Prisintervaller ufuldstændige; ukendt er ikke nul","Stadig planlagt","lader","ladere","Opladning pr. køretøj og lader","Ingen verificeret målt eller planlagt effekt i perioden","Indstil lademål","Jeg vil lade op til","Batterimål (%)","Ekstra energi (kWh)","Ladetid (minutter)","Ladebudget (€)","Mængde","Gem lademål","Vejledende energibudget, ikke en garanteret elregning","Planlæg opladning","Skjul ladeplan","Hvornår skal bilen være klar?","Indstil engangs- eller dagligt klar-tidspunkt","Tilføj gæst eller køretøj","Lademønster","Maksimumpris pr. kWh","Næste opladning","Mangel","Målt effekt tilhører laderen; køretøjet kan være ukendt","Ingen kvalificeret tidslinje"],"nb":["Samlet lading · Effekt og pris","Skygget planlagt · omrisset godkjent · fylt målt · prislinje","Effekt","Pris utilgjengelig","referansepris, ikke en faktura","Prisintervaller ufullstendige; ukjent er ikke null","Fortsatt planlagt","lader","ladere","Lading per kjøretøy og lader","Ingen verifisert målt eller planlagt effekt i perioden","Sett lademål","Jeg vil lade til","Batterimål (%)","Ekstra energi (kWh)","Ladetid (minutter)","Ladebudsjett (€)","Mengde","Lagre lademål","Veiledende energibudsjett, ikke garantert strømregning","Planlegg lading","Skjul ladeplan","Når må bilen være klar?","Sett engangs- eller daglig klartid","Legg til gjest eller kjøretøy","Lademønster","Makspris per kWh","Neste lading","Underskudd","Målt effekt gjelder laderen; kjøretøy kan være ukjent","Ingen kvalifisert tidslinje"],"sv":["Total laddning · Effekt och pris","Skuggat planerat · kontur accepterat · fyllt uppmätt · prislinje","Effekt","Pris saknas","referenspris, inte en faktura","Prisintervall ofullständiga; saknat värde är inte noll","Återstår planerat","laddare","laddare","Laddning per fordon och laddare","Ingen verifierad uppmätt eller planerad effekt under perioden","Ange laddmål","Jag vill ladda till","Batterimål (%)","Extra energi (kWh)","Laddtid (minuter)","Laddbudget (€)","Belopp","Spara laddmål","Ungefärlig energibudget, ingen garanterad elräkning","Schemalägg laddning","Dölj laddschema","När ska fordonet vara klart?","Ställ in engångs- eller daglig klartid","Lägg till gäst eller fordon","Laddmönster","Maxpris per kWh","Nästa laddning","Underskott","Uppmätt effekt tillhör laddaren; fordonet kan vara okänt","Ingen kvalificerad tidslinje"]})){
  MC_NOVICE_UX_WORDS.forEach((key,index)=>{MC_TEXT[locale][key]=translations[index];});
}
const MC_DAY_NAMES={
  mon:"Monday",tue:"Tuesday",wed:"Wednesday",thu:"Thursday",
  fri:"Friday",sat:"Saturday",sun:"Sunday"
};
for(const [locale,terms] of Object.entries({
  nl:{"Once":"Eenmalig","Daily":"Dagelijks","Specific days":"Specifieke dagen",
    "Monday":"Maandag","Tuesday":"Dinsdag","Wednesday":"Woensdag",
    "Thursday":"Donderdag","Friday":"Vrijdag","Saturday":"Zaterdag","Sunday":"Zondag",
    "Allowed charging times":"Toegestane laaduren","Charging days":"Laaddagen",
    "No day selected":"Dag niet geselecteerd","Window enabled":"Venster actief",
    "Window disabled":"Geen venster","Start hour":"Startuur","End hour":"Einduur",
    "Select at least one weekday":"Selecteer minstens één weekdag"},
  fr:{"Once":"Une fois","Daily":"Chaque jour","Specific days":"Jours spécifiques",
    "Monday":"Lundi","Tuesday":"Mardi","Wednesday":"Mercredi","Thursday":"Jeudi",
    "Friday":"Vendredi","Saturday":"Samedi","Sunday":"Dimanche",
    "Allowed charging times":"Heures de recharge autorisées","Charging days":"Jours de recharge",
    "No day selected":"Jour non sélectionné","Window enabled":"Plage active",
    "Window disabled":"Aucune plage","Start hour":"Début","End hour":"Fin",
    "Select at least one weekday":"Sélectionnez au moins un jour"},
  de:{"Once":"Einmalig","Daily":"Täglich","Specific days":"Bestimmte Tage",
    "Allowed charging times":"Erlaubte Ladezeiten"},
  es:{"Once":"Una vez","Daily":"Diario","Specific days":"Días específicos",
    "Allowed charging times":"Horarios de carga permitidos"},
  da:{"Once":"Én gang","Daily":"Dagligt","Specific days":"Bestemte dage",
    "Allowed charging times":"Tilladte ladetider"},
  nb:{"Once":"Én gang","Daily":"Daglig","Specific days":"Bestemte dager",
    "Allowed charging times":"Tillatte ladetider"},
  sv:{"Once":"En gång","Daily":"Dagligen","Specific days":"Specifika dagar",
    "Allowed charging times":"Tillåtna laddtider"}
}))Object.assign(MC_TEXT[locale],terms);
for(const [locale,entries] of Object.entries({"nl":{"Automatic enabled":"Automatisch actief","Automatic paused":"Automatisch gepauzeerd","Not charging":"Laadt niet","Save or cancel your changes first":"Sla eerst je wijzigingen op of annuleer ze"},"fr":{"Automatic enabled":"Automatique activé","Automatic paused":"Automatique en pause","Not charging":"Ne charge pas","Save or cancel your changes first":"Enregistrez ou annulez d’abord vos modifications"},"de":{"Automatic enabled":"Automatik aktiv","Automatic paused":"Automatik pausiert","Not charging":"Lädt nicht","Save or cancel your changes first":"Änderungen zuerst speichern oder verwerfen"},"es":{"Automatic enabled":"Automático activado","Automatic paused":"Automático en pausa","Not charging":"Sin carga","Save or cancel your changes first":"Guarde o cancele primero los cambios"},"da":{"Automatic enabled":"Automatisk aktiveret","Automatic paused":"Automatisk sat på pause","Not charging":"Lader ikke","Save or cancel your changes first":"Gem eller annuller først ændringerne"},"nb":{"Automatic enabled":"Automatisk aktivert","Automatic paused":"Automatisk pauset","Not charging":"Lader ikke","Save or cancel your changes first":"Lagre eller avbryt endringene først"},"sv":{"Automatic enabled":"Automatik aktiverad","Automatic paused":"Automatik pausad","Not charging":"Laddar inte","Save or cancel your changes first":"Spara eller avbryt ändringarna först"}}))Object.assign(MC_TEXT[locale],entries);
for(const [locale,label] of Object.entries({"nl":"Actueel laadpaalvermogen","fr":"Puissance réelle de la borne","de":"Aktuelle Ladepunktleistung","es":"Potencia real del cargador","da":"Faktisk ladereffekt","nb":"Faktisk ladereffekt","sv":"Aktuell laddareffekt"}))MC_TEXT[locale]["Actual charger power"]=label;
const MC_MODES = ["Automatic", "Solar", "Economy", "Ready By", "Force Charge", "Off"];
const MC_STYLE = [
  ":host{display:block;color:var(--primary-text-color,#20252b);font:inherit}",
  ".root{background:var(--ha-card-background,var(--card-background-color,#fff));border:1px solid var(--divider-color,#e5e7eb);border-radius:14px;padding:20px;box-shadow:0 1px 4px #0000000b}",
  ".heading{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}.heading-brand{display:flex;align-items:center;gap:10px;min-width:0}.heading-brand img{display:block;width:64px;height:64px;flex:0 0 64px;object-fit:contain;border-radius:4px}",
  "h2{font-size:20px;font-weight:650;line-height:1.4;margin:0 0 8px}h3{font-size:15px;font-weight:600;margin:0}p{margin:5px 0;line-height:1.5}",
  ".muted{color:var(--secondary-text-color,#65717e)}.small{font-size:12px}.value{font-weight:700;font-size:22px}",
  ".tabs,.controls,.chips{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}.tabs{gap:3px;border-bottom:1px solid var(--divider-color,#e5e7eb);margin-bottom:20px}",
  "input,button,select,textarea,a.action{font:inherit;border:1px solid var(--divider-color,#cfd6de);background:var(--card-background-color,#fff);color:inherit;border-radius:8px;padding:9px 11px;cursor:pointer;text-decoration:none;min-height:40px}.tabs button{border:0;border-bottom:3px solid transparent;border-radius:0;background:transparent;padding:10px 13px;color:var(--secondary-text-color,#667085)}",
  ".tabs button[aria-selected=true]{color:var(--primary-color,#1976d2);border-bottom-color:var(--primary-color,#1976d2);background:transparent;font-weight:650}button.active{background:var(--primary-color,#1976d2);color:var(--text-primary-color,#fff);border-color:var(--primary-color,#1976d2)}",
  "button:focus-visible,input:focus-visible,textarea:focus-visible,select:focus-visible,a:focus-visible{outline:3px solid var(--primary-color,#1976d2);outline-offset:2px}.owner-group>summary:focus-visible{outline:2px solid var(--primary-color,#1976d2);outline-offset:-2px}",
  ".grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}",
  ".card{border:1px solid var(--divider-color,#e1e4e8);border-radius:10px;padding:14px;min-width:0;margin:8px 0}.settings-grid{display:grid;grid-template-columns:1fr;gap:8px;margin-top:8px}.settings-card{margin:0;min-height:0}.settings-card.expanded{min-width:0}.schedule-days{gap:4px}.schedule-days button{min-width:0;padding:7px 9px}.settings-heading{min-width:0;flex:1}.settings-heading p{margin-top:5px}.settings-card .row{align-items:flex-start}.config-code{white-space:pre-wrap;overflow-wrap:anywhere;padding:12px;border:1px solid var(--divider-color,#e1e4e8);border-radius:8px;background:var(--secondary-background-color,#f7f8fa);font-size:12px;line-height:1.5}",
  ".mc-icon{--mdc-icon-size:20px;display:inline-block;vertical-align:middle;margin-right:6px;flex:none;color:var(--primary-color,#1976d2)}.mc-icon.good{color:var(--success-color,#278355)}.mc-icon.warn{color:var(--warning-color,#b57418)}.mc-icon.bad{color:var(--error-color,#d43b38)}.mc-icon.quiet{color:var(--secondary-text-color,#65717e)}.mc-icon.solar{color:var(--warning-color,#b57418)}button .mc-icon{--mdc-icon-size:18px;color:inherit}.tabs .mc-icon{color:inherit}.metric .mc-icon{--mdc-icon-size:24px}.soc-track{height:8px;border-radius:6px;background:var(--divider-color,#ddd);overflow:hidden;margin:7px 0}.soc-fill{height:100%;background:var(--primary-color,#1976d2);border-radius:6px}.message[role=alert]{color:var(--error-color,#d43b38);white-space:pre-wrap;overflow-wrap:anywhere}",
  ".metric{background:transparent;border:1px solid var(--divider-color,#e1e4e8);border-radius:8px;padding:8px 10px;min-width:0}.metric p{margin:2px 0;line-height:1.35}.metric .value{font-size:19px;font-variant-numeric:tabular-nums}",
  ".row{display:flex;gap:10px;align-items:center;justify-content:space-between;flex-wrap:wrap}",
  ".details{margin-top:10px;padding-top:9px;border-top:1px solid var(--divider-color,#ddd)}.assignment-editor{display:flex;flex-wrap:wrap;gap:8px;align-items:center}.assignment-editor p{flex-basis:100%}.assignment-editor select{width:100%;min-width:0;max-width:100%;box-sizing:border-box}",
  ".pair{display:grid;grid-template-columns:1fr 1fr;gap:10px;padding:5px 0}",
  ".field{display:flex;flex-direction:column;gap:4px;margin:8px 0}.field label{font-size:13px;color:var(--secondary-text-color,#65717e)}",
  ".field input,.field select{width:100%;box-sizing:border-box;padding:10px;border:1px solid var(--divider-color,#cfd6de);background:var(--card-background-color,#fff);color:inherit;border-radius:8px}.yaml-editor{margin:12px 0;padding:18px;border:1px solid var(--divider-color,#ccd4de);border-radius:10px;max-width:100%;box-sizing:border-box}.yaml-editor textarea{display:block;width:100%;box-sizing:border-box;min-height:340px;resize:vertical;font:12px/1.5 ui-monospace,SFMono-Regular,Consolas,monospace;background:var(--secondary-background-color,#f7f8fa);margin-top:8px}.yaml-editor select{width:100%;max-width:100%;box-sizing:border-box}.yaml-actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}.yaml-editor pre{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.5}.yaml-error{border-left:3px solid var(--error-color,#bb3939);padding:8px 12px}.settings-toolbar{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0;align-items:center}",
  ".message{font-size:13px;margin:9px 0}.pending{color:var(--warning-color,#b57418)}.confirmed{color:var(--success-color,#278355)}",
  ".notice{border:1px solid var(--divider-color,#e5e7eb);border-radius:8px;padding:11px 13px;background:var(--secondary-background-color,#f6f8fa);margin:12px 0;font-size:13px}",
  ".error{border-color:var(--error-color,#d43b38)}.chart{overflow-x:auto;width:100%}",
  ".legend{display:flex;flex-wrap:wrap;gap:8px;font-size:12px;color:var(--secondary-text-color,#65717e)}.legend-toggle{font-size:12px;border:0;padding:4px;min-height:30px;background:transparent;color:inherit}.legend-toggle[aria-pressed=false]{opacity:.5;text-decoration:line-through}",
  ".dot{display:inline-block;width:11px;height:11px;margin-right:5px;border-radius:2px}",
  ".plan-lane{margin:10px 0;border:1px solid var(--divider-color,#d8dde3);border-radius:11px;padding:11px}",
  ".object-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,380px),1fr));gap:10px;margin:9px 0;align-items:stretch}.object-grid>.card{margin:0;min-width:0;display:flex;flex-direction:column}.object-grid>.expanded{min-width:0;grid-column:1/-1}.owner-draft-field{min-width:0}.owner-draft-field .field{margin:4px 0}.owner-inventory[data-owner-editor] .owner-fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr));gap:6px 16px;align-items:start}.owner-draft-actions{margin-top:10px;justify-content:flex-end}.charger-state-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px 12px;padding:8px 0}.charger-power{padding:8px 0;border-bottom:1px solid var(--divider-color,#ddd)}@media(min-width:800px){.charger-state-grid{grid-template-columns:repeat(auto-fit,minmax(105px,1fr))}}.setup-fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,230px),1fr));gap:0 12px}.setup-fields .field{min-width:0}.setup-fields>p{grid-column:1/-1}.goal-track,.goal-ticks{box-sizing:border-box}.session-summary{margin:8px 0;padding:8px 0;border-top:1px solid var(--divider-color,#ddd)}.session-metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(105px,1fr));gap:7px;margin:7px 0}",
  ".plan-lane svg{display:block;min-width:680px;width:100%;height:auto}",
  ".plan-lane .chart{margin-top:5px}",
  ".owner-inventory{margin-top:14px;border-top:1px solid var(--divider-color,#bbb);padding-top:12px}.owner-inventory>h4{font-size:15px;margin:0 0 9px}.owner-group{margin:7px 0 12px;padding:8px 10px;border:1px solid var(--divider-color,#ccc);border-radius:8px;min-width:0}.owner-group h4{font-size:13px;margin:0 0 8px}.owner-group .pair{word-break:break-word}.owner-configure{margin-top:8px}.owner-configure a{display:inline-block;margin-top:4px}.owner-hint{font-size:12px}.owner-inventory .row{flex-wrap:wrap}",
  ".combined-plan{margin:12px 0 18px}.combined-plan svg{display:block;width:100%;height:auto;min-width:0}.combined-plan .chart{overflow:hidden}.lane-summary{overflow-wrap:anywhere}.quick-goal{margin:10px 0;padding:10px;border:1px solid var(--divider-color,#ddd);border-radius:9px;background:var(--secondary-background-color,#f6f8fa)}.quick-goal h4{font-size:14px;margin:0 0 6px}.goal-controls{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(90px,1fr);gap:10px}.quick-goal button{margin-top:6px}.schedule-editor{margin:8px 0}.overview-actions{display:flex;gap:4px;flex-wrap:wrap;margin-top:6px}.goal-timing{line-height:1.4}.financial-details{padding:4px 0}.object-disclosure:not([open])>:not(summary){display:none}",
  "@media(max-width:600px){.goal-controls{grid-template-columns:1fr}.quick-goal{padding:9px}.combined-plan svg text{font-size:10px}.plan-lane{padding:8px}}",
  ".vehicle-summary{margin:8px 0}.vehicle-target{display:flex;align-items:baseline;gap:6px}.vehicle-soc{font-size:26px;line-height:1.2}.vehicle-state{text-align:right}.vehicle-deadline{font-size:13px}.goal-outcome{border-top:1px solid var(--divider-color,#ddd);padding-top:6px;margin:6px 0}.goal-status{display:block;font-size:14px}.goal-metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:6px 0}.goal-metric{display:flex;flex-direction:column;gap:2px;overflow-wrap:anywhere}.goal-metric strong{font-size:15px}.goal-track{position:relative;height:20px;margin:5px 3px 4px;background:var(--secondary-background-color,#eaecef);border-radius:5px}.goal-window{position:absolute;top:5px;bottom:5px;border-radius:3px;box-sizing:border-box}.goal-window.conditional{opacity:.65;border:1px dashed currentColor}.goal-deadline-marker{position:absolute;top:-3px;bottom:-3px;border-left:2px dashed var(--primary-text-color,#222)}.goal-ticks{position:relative;height:17px;font-size:10px;display:block}.goal-ticks>span{position:absolute;white-space:nowrap}.schedule-days button{border-radius:20px;flex:1}.schedule-modes{gap:4px}.schedule-modes button{flex:1;min-width:0;padding:7px}.schedule-actions{justify-content:space-between}.schedule-time .field{display:flex;flex-direction:row;justify-content:space-between;align-items:center}.schedule-time input{width:auto;max-width:100%;min-width:0}.goal-timeline{margin:9px 0}",
  ".plan-key{display:flex;flex-wrap:wrap;gap:12px;align-items:center;margin:6px 0;font-size:12px}",
  ".plan-swatch{width:12px;height:12px;border-radius:3px;display:inline-block;margin-right:4px}",
  ".operational-indicator{display:inline-flex;align-items:center;gap:5px;font-size:11px;font-weight:500;white-space:nowrap}.operational-indicator:before{content:'';width:8px;height:8px;flex:none;border-radius:50%;background:var(--secondary-text-color,#858585)}.operational-indicator.charging:before{background:var(--success-color,#25833b)}.operational-indicator.problem:before{background:var(--error-color,#c62828)}.operational-indicator.ready:before{background:var(--success-color,#25833b)}.operational-indicator.problem{white-space:normal;text-align:right}",
  ".plan-caution{font-size:12px;color:var(--secondary-text-color,#65717e);line-height:1.5}",
  "svg{width:100%;min-width:440px;height:220px}svg text{fill:var(--secondary-text-color,#65717e);font-size:11px}",
  "@media(max-width:600px){.root{padding:12px}.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.metric{padding:10px}.metric .value{font-size:18px;overflow-wrap:anywhere}.tabs{display:flex;overflow-x:auto;flex-wrap:nowrap}.tabs button{font-size:12px;padding:9px 10px;white-space:nowrap;flex-shrink:0}.settings-grid{grid-template-columns:1fr}}",
  // Calm dense object-first D0/D1 cards; D3/D4 properties are native
  // keyboard-accessible foldable rows, never a simultaneous 82-field form.
  ".object-card{margin:9px 0;padding:14px 16px;border-radius:12px;box-shadow:0 1px 2px #00000009}.object-card>.row:first-child{padding-bottom:7px;border-bottom:1px solid var(--divider-color,#e5e7eb)}.object-card h3{font-size:15px;letter-spacing:-.01em}.object-card>.pair{padding:4px 0}.object-card .plan-key{margin:7px 0}",
  ".topic-card>.topic-actions{margin-top:auto}.topic-card>.overview-actions,.topic-card>.controls,.topic-actions,.site-actions{display:flex;flex-wrap:wrap;gap:6px;width:100%;box-sizing:border-box}.topic-card>.overview-actions>button,.topic-card>.controls>button,.topic-actions>button,.site-actions>button{flex:1 1 112px;min-width:0;min-height:40px;justify-content:center;text-align:center;white-space:normal;line-height:1.2}.topic-card .operational-indicator{font-size:14px;font-weight:650;white-space:normal}.topic-card .operational-indicator:before{width:10px;height:10px}.topic-card>.row:first-child{min-height:32px}.topic-card .financial-headline{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;margin:8px 0}.financial-headline>.metric{padding:10px}.metric.metric-link{display:block;text-align:start;width:100%;color:inherit;font-weight:inherit;cursor:pointer;white-space:normal;background:transparent}.metric.metric-link .mc-icon{color:var(--primary-color,#1976d2)}.metric.metric-link:hover,.metric.metric-link:focus-visible{border-color:var(--primary-color,#0099bd)}.topic-card .financial-headline .value{font-size:17px}.site-metrics,.site-finance{grid-template-columns:repeat(2,minmax(0,1fr))}.site-finance>.financial-headline{display:contents}.site-mode-label{width:100%;margin:4px 0;font-weight:600}.settings-card .native-number{display:grid;grid-template-columns:minmax(0,1fr) minmax(120px,240px);align-items:center;gap:10px}.native-number>.row{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:6px}.native-number>.row>button{white-space:nowrap}.native-number>.row>input{min-width:0}.topic-card>.topic-actions+details{margin-top:9px}@media(max-width:600px){.site-metrics{grid-template-columns:repeat(2,minmax(0,1fr))}.settings-card .native-number{grid-template-columns:1fr}.topic-card>.topic-actions>button,.topic-actions>button,.site-actions>button{flex-basis:100px}}",
  ".topic-card{padding:12px;gap:6px}.topic-card>p{margin:0}.topic-card>.row:first-child{align-items:flex-start;gap:8px}.topic-card>.row:first-child h3{flex:1;min-width:0;font-size:17px;overflow-wrap:anywhere}.topic-card .operational-indicator{max-width:50%;text-align:right}.control-label{margin:0!important}.topic-card .topic-quick{margin-top:auto;display:grid;gap:6px}.topic-actions.charge-controls{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}.topic-actions.planning-controls{display:flex;flex-wrap:wrap;gap:6px}.topic-actions.planning-controls>button{flex:1 1 110px}.topic-actions.charge-controls>button{width:100%;min-height:42px;padding:6px}.topic-card .object-disclosure{margin:0;border-radius:7px}.topic-card .object-disclosure>summary{padding:7px 10px}.topic-card .financial-headline{margin:0}.topic-card .financial-headline .metric{padding:7px 9px}.topic-card .vehicle-summary{margin:0}.topic-card .goal-outcome{margin:0}.topic-card .manual-summary,.manual-editor{border:1px solid var(--divider-color,#ddd);border-radius:8px;padding:10px}.topic-card .quick-assignment{margin:0}.topic-card .charger-power{min-height:26px;padding:5px 0}.topic-card .charger-power .value{font-size:18px}.topic-card .financial-headline .value{line-height:1.2}.topic-card:has(>details[open]){min-width:0}.settings-grid:has(>.expanded){align-items:start}.topic-card>*,.settings-card>*{min-width:0;max-width:100%;box-sizing:border-box}.topic-card .pair,.settings-card .pair,.owner-field-value{overflow-wrap:anywhere}.topic-card .session-metrics{grid-template-columns:repeat(2,minmax(0,1fr))}.finance-period-row,.finance-group-row{display:grid;grid-template-columns:minmax(0,1fr) auto auto;gap:6px;padding:8px 0;align-items:center;border-bottom:1px solid var(--divider-color,#ddd);overflow-wrap:anywhere}.finance-period-note{grid-column:1/-1}.finance-group-row>button{min-width:0;white-space:normal}.finance-session-controls{flex-wrap:wrap}.finance-session-controls>.field{flex:1;min-width:0}.configuration-rows{display:grid;gap:4px;margin:10px 0}.configuration-rows .owner-field{min-width:0}.topic-card .dashboard-field-edit{min-width:0;max-width:100%}.topic-card .charge-controls button.active{font-weight:650}.compact-owner.topic-card{padding:14px}",
  ".vehicle-state>button{min-height:27px;padding:3px 7px;font-size:11px;margin-top:4px}.topic-card .plan-link>button{min-height:32px;font-size:12px}.topic-card .topic-actions.planning-controls{display:grid;grid-template-columns:repeat(2,minmax(0,1fr))}.topic-card .topic-actions.planning-controls>button{width:100%;min-height:40px}.topic-card .topic-quick{margin-top:auto}.topic-card .vehicle-state{max-width:52%}.topic-card .vehicle-target{flex-wrap:wrap}.topic-card .control-note{line-height:1.35}",
  ".topic-card>.row:first-child{align-items:center}.topic-card>.owner-group>summary{font-size:13px}.topic-card .details{margin:0}.topic-card .native-number,.settings-card .native-number{display:grid;grid-template-columns:minmax(0,1fr) minmax(110px,175px);align-items:center;gap:8px}.topic-card .native-number .row,.settings-card .native-number .row{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:5px}.topic-card .native-number input,.settings-card .native-number input{width:100%;box-sizing:border-box}.topic-card .operational-indicator{font-size:13px}.topic-card .goal-outcome p{margin:3px 0}.topic-card .goal-outcome{padding:5px 0}.topic-card.compact-owner .vehicle-soc{font-size:26px}.topic-card .manual-editor .topic-actions>button{flex:1 1 100px}.owner-group>summary .operational-indicator{margin-left:8px}.settings-grid{align-items:stretch}.settings-card .row{gap:8px}.settings-card .row>span:nth-child(2){flex:1;min-width:0;text-align:right;overflow-wrap:anywhere}@media(max-width:600px){.topic-card .native-number,.settings-card .native-number{grid-template-columns:minmax(0,1fr) minmax(90px,135px)}.topic-card .operational-indicator{font-size:12px}}",
  ".goal-outcome[hidden],.goal-outcome>[hidden],.owner-group[hidden],.command-feedback[hidden],.manual-summary[hidden],.charger-power>[hidden]{display:none!important}.finance-session-link{align-self:flex-start;border:0;background:transparent;padding:2px 0;min-height:32px;font-size:12px;color:var(--primary-color,#1976d2)}.compact-owner{padding:10px 12px}.compact-owner .vehicle-summary{margin:4px 0}.compact-owner .vehicle-soc{font-size:20px}.compact-owner .vehicle-deadline{font-size:12px}.compact-owner .goal-outcome{margin:3px 0;padding-top:3px}.compact-owner .object-disclosure{margin:3px 0}.compact-owner .overview-actions{margin:4px 0}.compact-owner .financial-headline{margin:3px 0}",
  ".object-card .controls{margin:10px 0 4px}.object-card .quick-goal{margin:10px 0;background:transparent}.object-card .details{margin-top:14px}.object-card>.small{color:var(--secondary-text-color,#667085)}",
  ".owner-inventory{margin:16px 0 0;border-top:1px solid var(--divider-color,#d9dce2);padding:12px 0 0}.owner-inventory>h4{font-size:14px;margin:0 0 8px}.owner-group{margin:6px 0;padding:0;overflow:hidden;border-radius:9px;background:var(--card-background-color,#fff)}",
  ".owner-group>summary{cursor:pointer;padding:11px 12px;font-size:13px;font-weight:600;display:list-item;list-style-position:inside;user-select:none}.owner-group>summary:hover{background:var(--secondary-background-color,#f6f8fa)}.owner-group[open]>summary{border-bottom:1px solid var(--divider-color,#e1e4e8)}.owner-summary-count{font-size:11px;font-weight:400;color:var(--secondary-text-color,#65717e);margin-left:7px}",
  ".owner-fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,285px),1fr));gap:0 16px;padding:3px 12px 8px}.owner-field{display:flex;justify-content:space-between;align-items:flex-start;gap:8px;min-width:0;padding:7px 0;border-bottom:1px solid var(--divider-color,#e1e4e8)}.owner-field:last-child{border-bottom:0}.owner-field-info{flex:1;min-width:0;overflow-wrap:anywhere}.owner-field-label{font-size:11px;color:var(--secondary-text-color,#65717e);line-height:1.35}.owner-field-value{font-size:12px;font-weight:550;line-height:1.35;margin-top:3px;overflow-wrap:anywhere}.owner-field button{min-height:27px;padding:3px 8px;font-size:11px;border-radius:6px;white-space:nowrap;background:transparent}",
  "button.entity-reference,.owner-field button.entity-reference{background:transparent;border:0;color:var(--primary-color);text-decoration:underline;font:inherit;white-space:normal;overflow-wrap:anywhere;max-width:100%;text-align:left;padding:4px 0;min-height:32px}",
  ".goal-outcome .object-disclosure>summary{padding:9px 10px;overflow-wrap:anywhere;white-space:normal}.goal-summary-values{display:block;font-weight:400;margin:4px 0;line-height:1.35}.goal-evidence{min-width:0}.goal-outcome .configuration-rows{padding:0 10px}.goal-evidence .configuration-rows{padding:0}@media(max-width:600px){.goal-outcome .object-disclosure>summary{min-height:44px;box-sizing:border-box}.topic-actions.charge-controls>button,.site-actions>button{min-height:44px}}",
  ".owner-inventory>.owner-configure{margin-top:10px;display:flex;flex-wrap:wrap;align-items:center;gap:8px}.owner-inventory>.owner-configure p{flex-basis:100%}.owner-inventory>button{margin:8px 0;min-height:34px}",
  "@media(max-width:600px){.object-card{padding:11px}.owner-fields{grid-template-columns:1fr}.owner-group>summary{padding:12px 9px}.pair{grid-template-columns:minmax(0,42%) minmax(0,58%);gap:9px}}",
  ".quick-assignment{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;padding:9px 0}.quick-assignment label{font-weight:600;font-size:13px}.quick-vehicle-select{flex:1;min-width:155px;max-width:360px;min-height:38px;background:var(--card-background-color,#fff);color:var(--primary-text-color,#1f2937);border:1px solid var(--divider-color,#d6dce4);border-radius:8px;padding:6px 12px;cursor:pointer}.quick-vehicle-select:disabled{opacity:.65;cursor:default}",
  ".quick-owner-panel{margin:12px 0}.quick-owner-line{display:grid;grid-template-columns:minmax(140px,1fr) minmax(210px,2fr) minmax(110px,1fr);align-items:center;gap:16px;padding:7px 0;border-bottom:1px solid var(--divider-color,#e7e9ed)}.quick-owner-line:last-child{border-bottom:0}.quick-owner-line .quick-assignment{margin:0;padding:3px 0}.quick-owner-line .quick-assignment label{display:none}.mc-apex{position:relative;isolation:isolate;min-height:165px;max-width:100%;overflow:hidden}.mc-apex svg{min-width:0!important}.mc-apex .apexcharts-legend{position:absolute;max-width:100%;overflow:hidden}.combined-plan .mc-apex{min-height:290px}",
  "@media(max-width:650px){.quick-owner-line{grid-template-columns:1fr;gap:3px}.quick-owner-line .quick-vehicle-select{max-width:none}.quick-assignment{align-items:flex-start}.quick-assignment label{flex:0 0 100%}}",
  ".settings-grid{align-items:start}.object-grid{align-items:stretch}.object-grid>.topic-card{align-self:stretch;height:auto;min-height:0}.object-grid>.topic-card.expanded{grid-column:1/-1}.topic-card .topic-quick{margin-top:0}.topic-card>.topic-actions{margin-top:0}.topic-card>.financial-headline{margin-top:0}.topic-card .active-session .session-metrics{gap:4px 8px}.topic-card .active-session .session-metrics .metric{padding:5px 7px}.topic-card .active-session{margin:2px 0;padding:5px 0}.topic-card>.object-disclosure:last-child{margin-bottom:0}.topic-card>.topic-quick:empty{display:none}.dashboard-edit-actions[hidden]{display:none!important}.compact-plan-lane .plan-lane{border:0;margin:0}.compact-plan-lane .owner-group{margin:7px 0}.header-actions{justify-content:flex-end}.detail-level{display:flex;gap:3px;flex-wrap:wrap}.detail-level button{padding:5px 9px}.charger-power>.small:last-child{flex-basis:100%;text-align:right}.operational-indicator.charging,.operational-indicator.ready{color:var(--success-color,#278355)}.operational-indicator.problem{color:var(--error-color,#c62828)}.operational-indicator.unknown{color:var(--warning-color,#b57418)}.operational-indicator.unknown:before{background:var(--warning-color,#b57418)}.operational-indicator.idle{color:var(--secondary-text-color,#65717e)}.charge-controls>button[data-primary-action=true]:not(:disabled),button[data-mc-charging-options][data-primary-action=true]:not(:disabled){background:var(--primary-color,#1976d2);color:var(--text-primary-color,#fff);border-color:var(--primary-color,#1976d2)}.charge-controls>button[data-mc-live-command=manual_stop][data-primary-action=true]:not(:disabled){background:transparent;color:var(--error-color,#c62828);border-color:var(--error-color,#c62828)}.charge-controls>button:disabled{opacity:.55;cursor:not-allowed}.plan-lane .plan-key{margin:2px 0}.plan-summary{margin:6px 0}.finance-chart-panel{margin:12px 0;min-width:0}.finance-chart-panel h4{margin:8px 0;font-size:13px}.finance-chart{border-top:1px solid var(--divider-color,#ddd);padding:4px 0;min-width:0}.finance-chart .chart{overflow:hidden}.finance-chart .mc-apex{min-height:200px}.finance-chart .legend{margin:0 0 6px}.topic-card:has(>details[open]){align-self:stretch}.topic-card .goal-outcome{border-top:0}.topic-card .financial-headline{gap:6px}",
  ".finance-totals{grid-template-columns:repeat(auto-fit,minmax(min(100%,160px),1fr))}.finance-totals .value{overflow-wrap:anywhere}.owner-group>summary{overflow-wrap:anywhere}.owner-summary-count{display:inline-block;max-width:100%;overflow-wrap:anywhere}.root{container-type:inline-size}",
  "@container(max-width:600px){.tabs{display:flex;overflow-x:auto;flex-wrap:nowrap}.tabs button{white-space:nowrap;flex-shrink:0;min-height:44px}.topic-card .topic-actions>button,.site-actions>button,.topic-actions.charge-controls>button,.planning-controls>button,.dashboard-edit-actions>button{min-height:44px}.finance-totals{grid-template-columns:repeat(2,minmax(0,1fr))}.finance-totals .metric .value{font-size:16px}.goal-controls,.settings-grid{grid-template-columns:1fr}.owner-inventory[data-owner-editor] .owner-fields{grid-template-columns:1fr}.finance-session-controls .field{flex-basis:100%}.owner-field button:not(.entity-reference){min-height:44px}.goal-summary-values{overflow-wrap:anywhere}}"
].join("");

function mcEl(tag, css, text) {
  const node = document.createElement(tag);
  if (css) node.className = css;
  if (text !== undefined && text !== null) node.textContent = mcTr(text);
  return node;
}
const MC_ICONS={
  "Overview":"view-dashboard-outline","Charging Plan":"calendar-clock","Charging plan":"calendar-clock",
  "Chargeable Assets":"car-electric-outline","Chargers":"ev-station","Finance & Consumption":"chart-bar","View finance":"chart-bar","Settings":"cog-outline",
  "Refresh":"refresh","Automatic":"auto-fix","Solar":"solar-power","Economy":"cash","Ready By":"clock-check-outline",
  "Force Charge":"lightning-bolt","Off":"power","Save":"content-save-outline","Cancel":"close",
  "Edit YAML":"code-json","Close YAML editor":"close","Edit":"pencil-outline",
  "Stop charging":"stop-circle-outline","Start charging":"play-circle-outline","Pause charging":"pause-circle-outline",
  "Resume charging":"play-circle-outline","Schedule charging":"calendar-clock","Set charging goal":"target",
  "Save charging goal":"content-save-outline","Add asset":"plus","Add charger":"plus",
  "Active chargers":"ev-station","Actual power":"lightning-bolt","Effective charging power":"lightning-bolt",
  "Current price":"currency-eur","Spot price":"currency-eur","Variable reference price":"currency-eur",
  "Solar production":"solar-power","Solar surplus":"white-balance-sunny","Home consumption":"home-lightning-bolt-outline",
  "Grid power":"transmission-tower","Energy today":"lightning-bolt-outline","Charging cost today":"wallet-outline","Battery":"battery-outline","Target":"target","Connection":"connection",
  "Charger":"ev-station","Active session":"clock-outline","Measured session energy":"flash",
  "Charging site":"home-outline","Sources & bindings":"link-variant","Charging strategy":"tune-variant",
  "Safety & limits":"shield-check-outline","Integrations":"puzzle-outline"
};
function mcIconLabel(node, text, icon, tone=""){
  if(!icon)return node;
  const el=mcEl("ha-icon","mc-icon"+(tone?" "+tone:""));
  el.setAttribute("icon","mdi:"+icon);
  el.setAttribute("aria-hidden","true");
  node.textContent=mcTr(text);
  if(typeof node.prepend==="function")node.prepend(el);
  else node.append(el);
  return node;
}
function mcIconFor(text){
  if(MC_ICONS[text])return MC_ICONS[text];
  return Object.entries(MC_ICONS).find(([key])=>mcTr(key)===text)?.[1];
}
function mcAssetIcon(a){
  return a.temporary?"account-clock-outline":({car:"car-electric-outline",bicycle:"bicycle",
    motorcycle:"motorbike",scooter:"scooter-electric",other:"battery-outline"}[a.kind]||"battery-outline");
}
function mcSocBar(container,observation,color){
  if(observation?.quality!=="ok"||typeof observation.value!=="number"||
      !Number.isFinite(observation.value)||observation.value<0||observation.value>100)return;
  const track=mcEl("div","soc-track");track.setAttribute("role","progressbar");
  track.setAttribute("aria-label",mcTr("Battery"));track.setAttribute("aria-valuemin","0");
  track.setAttribute("aria-valuemax","100");track.setAttribute("aria-valuenow",String(observation.value));
  const fill=mcEl("div","soc-fill");fill.style.width=observation.value+"%";if(color)fill.style.background=color;track.append(fill);container.append(track);
}
function mcButton(text, action, css) {
  const node = mcEl("button", css || "", text);
  node.type = "button";
  node.addEventListener("click", action);
  return mcIconLabel(node,text,mcIconFor(text));
}
function mcMetric(label,value,qualification="",tone="",action=null){
  const cell=mcEl(action?"button":"div","metric"+(action?" metric-link":""));
  if(action){cell.type="button";cell.addEventListener("click",action);cell.setAttribute("aria-label",mcTr(label)+" · "+mcTr("View finance"));}
  cell.append(mcIconLabel(mcEl("p","muted small",label),label,mcIconFor(label),tone),
    mcEl("div","value",value));
  if(qualification)cell.append(mcEl("p","muted small",mcTr(qualification)));
  return cell;
}
function mcObservationMissing(observation){
  if(observation?.reason==="SOURCE_NOT_SELECTED")return mcTr("Not configured");
  if(observation?.quality==="stale")return mcTr("Data not up to date");
  if(observation?.quality==="unavailable")return mcTr("Unavailable");
  return mcTr("Unknown");
}
function mcPowerValue(observation){
  return observation?.quality==="ok"&&Number.isFinite(observation.value)
    ?observation.value.toFixed(2)+" kW":mcObservationMissing(observation);
}
function mcSocText(observation){
  if(observation?.quality==="ok")return mcValue(observation,"%");
  if(observation?.quality==="stale"&&Number.isFinite(observation.last_value))
    return observation.last_value+"%";
  return "—";
}
function mcValue(observation, suffix) {
  if (!observation || observation.quality !== "ok" || observation.value === null || observation.value === undefined) return mcObservationMissing(observation);
  if (typeof observation.value === "boolean") return mcTr(observation.value ? "Connected" : "Disconnected");
  return String(observation.value) + (suffix || "");
}
function mcTime(value, zone) {
  if (!value) return mcTr("Not set");
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? mcTr("Unknown") : date.toLocaleString(undefined, {timeZone: zone || "UTC", month:"short",day:"numeric",hour:"2-digit",minute:"2-digit"});
}
// Delegate inspection to Home Assistant, not to another MultiCharge editor.
function mcEntityReference(entityId){
  if(typeof entityId!=="string"||!/^\w+\.\w+$/.test(entityId))
    return mcEl("span","",entityId||"Not configured");
  const link=mcEl("button","entity-reference");
  link.type="button";
  link.textContent=entityId;
  link.setAttribute("data-entity-reference",entityId);
  link.addEventListener("click",()=>link.dispatchEvent(new CustomEvent("hass-more-info",{
    detail:{entityId},bubbles:true,composed:true
  })));
  return link;
}
function mcPair(target, left, right) {
  const pair=mcEl("div","pair");
  pair.append(mcIconLabel(mcEl("span","muted",left),left,mcIconFor(left)),right?.tagName?right:mcEl("span","",right));
  target.append(pair);
}
function mcSVG(tag, attrs, text) {
  const node=document.createElementNS("http://www.w3.org/2000/svg",tag);
  for (const [name,value] of Object.entries(attrs||{})) node.setAttribute(name,String(value));
  if(text!==undefined)node.textContent=mcTr(text);
  return node;
}


function mcNewOwnerId(name,records,prefix){
  const root=String(name||"").normalize("NFKD").replace(/\p{Mark}/gu,"").toLowerCase().replace(/[^a-z0-9]+/g,"_").replace(/^_|_$/g,"")||prefix;
  const used=new Set(records.map(row=>row.id));
  let id=root,ordinal=2;
  while(used.has(id))id=root+"_"+ordinal++;
  return id;
}
function mcPlanName(slot,configuration,labels){
  const charger=(configuration.chargers||[]).find(c=>c.id===slot.charger_id);
  const asset=(configuration.assets||[]).find(a=>a.id===slot.asset_id);
  const car=asset?asset.name:(slot.asset_id||"Unidentified");
  const station=charger?charger.name:(slot.charger_id||"Unknown charger");
  return labels==="vehicle"?car:labels==="charger"?station:car+" · "+station;
}

// One Basic-style power/price overview above the existing per-Charger lanes.
// Never invent unavailable meter samples, convert a quote to a bill, or
// attribute anonymous historical power to today's selected vehicle.
// One local immutable MIT library shared by the native panel and card.
// The browser must never fetch a third-party CDN or masquerade SVG as Apex.
let mcApexLibrary=null;
function mcEnsureApex(){
  const local=()=>globalThis.RobotixMultiChargeApex3491;
  if(typeof local()==="function")return Promise.resolve(local());
  if(mcApexLibrary)return mcApexLibrary;
  mcApexLibrary=new Promise((resolve,reject)=>{
    if(typeof document==="undefined"||!document.head){
      reject(Error("Local ApexCharts requires a real browser"));return;
    }
    const existing=document.querySelector?.('script[data-multicharge-apex="3.49.1-private"]');
    const node=existing||document.createElement("script");
    const fail=error=>{node.remove();reject(error);};
    node.addEventListener("load",()=>{
      if(typeof local()==="function")resolve(local());
      else fail(Error("Bundled ApexCharts did not initialize"));
    },{once:true});
    node.addEventListener("error",()=>fail(Error("Bundled ApexCharts unavailable")),{once:true});
    if(!existing){
      node.async=true;
      node.src="/robotix_multicharge/frontend/vendor/apexcharts.min.js?v="+MC_FRONTEND_VERSION;
      node.dataset.multichargeApex="3.49.1-private";
      document.head.append(node);
    }
  }).catch(error=>{mcApexLibrary=null;throw error;});
  return mcApexLibrary;
}
function mcPlotBounds(plot){
  const lines=[...plot.querySelectorAll(".apexcharts-gridline")];
  const horizontal=lines.map(el=>el.getBoundingClientRect())
    .filter(r=>r.width>20&&r.height<3).sort((a,b)=>b.width-a.width)[0];
  if(horizontal)return {left:horizontal.left,right:horizontal.right};
  return null;
}
function mcDisposeChart(plot){
  const chart=plot._mcApex;plot._mcApex=null;
  try{chart?.destroy();}catch(_){}
}
function mcSchedulePlanAlignment(root){
  if(!root?.querySelectorAll||root.host?.isConnected===false||typeof window==="undefined")return;
  if(root._mcAlignBusy){root._mcAlignPending=true;return;}
  if(root._mcAlignTimer!=null)return;
  root._mcAlignTimer=setTimeout(async()=>{
    root._mcAlignTimer=null;root._mcAlignBusy=true;
    try{
      for(let pass=0;pass<4;pass++){
        if(root.host?.isConnected===false)return;
        const plots=[...root.querySelectorAll(".mc-apex")].filter(p=>p.getBoundingClientRect().width>0);
        if(!plots.length||plots.some(p=>!p._mcApex||!mcPlotBounds(p)))return;
        const bounds=plots.map(p=>({p,...mcPlotBounds(p)}));
        // Recover natural grid edges before our additional padding. This
        // allows axes to expand again after resizing or changing series.
        const left=Math.max(...bounds.map(b=>b.left-(b.p._mcExtraLeft||0)));
        const right=Math.min(...bounds.map(b=>b.right+(b.p._mcExtraRight||0)));
        if(right-left<40)return;
        const updates=[];
        for(const b of bounds){
          const l=Math.max(0,Math.round(left-(b.left-(b.p._mcExtraLeft||0))));
          const r=Math.max(0,Math.round((b.right+(b.p._mcExtraRight||0))-right));
          if(Math.abs(l-(b.p._mcExtraLeft||0))<=1&&Math.abs(r-(b.p._mcExtraRight||0))<=1)continue;
          b.p._mcExtraLeft=l;b.p._mcExtraRight=r;
          updates.push(b.p._mcApex.updateOptions({grid:{padding:{left:3+l,right:8+r}}},false,false,false));
        }
        if(updates.length)await Promise.all(updates);
        else break;
      }
      const bounds=[...root.querySelectorAll(".mc-apex")].filter(p=>p.getBoundingClientRect().width>0).map(mcPlotBounds).filter(Boolean);
      if(!bounds.length)return;
      const left=Math.max(...bounds.map(b=>b.left)),right=Math.min(...bounds.map(b=>b.right));
      for(const block of root.querySelectorAll(".goal-timeline")){
        const box=block.getBoundingClientRect();
        if(!box.width)continue;
        for(const el of block.querySelectorAll(".goal-track,.goal-ticks")){
          el.style.marginLeft=Math.max(0,left-box.left)+"px";
          el.style.marginRight=Math.max(0,box.right-right)+"px";
        }
      }
    }catch(error){
      // Chart rendering stays usable; a failed alignment is not hidden from
      // browser acceptance (which compares actual geometry).
      console.warn("MultiCharge plot alignment",error);
    }finally{
      root._mcAlignBusy=false;
      if(root._mcAlignPending){root._mcAlignPending=false;mcSchedulePlanAlignment(root);}
    }
  },0);
}
function mcMountApex(plot,options){
  plot.className+=" mc-apex";
  plot.setAttribute("role","img");
  plot.setAttribute("aria-label",options.chart?.id||"MultiCharge power timeline");
  plot.setAttribute("data-chart-engine","apexcharts-3.49.1");
  plot.setAttribute("data-range-start",String(options.xaxis.min));
  plot.setAttribute("data-range-end",String(options.xaxis.max));
  plot._mcSignature=JSON.stringify(options, (key,value)=>typeof value==="function"?String(value):value);
  const key=mcEl("div","legend");
  const legendGroups=new Map();
  for(const [i,series] of (options.series||[]).entries()){
    if(!series.data?.length)continue;
    const owner=options._mcLegendOwners?.[i];
    const key=owner?.key||series.name;
    if(!legendGroups.has(key))legendGroups.set(key,{label:owner?.label||series.name,names:[],color:options.colors[i]});
    legendGroups.get(key).names.push(series.name);
  }
  for(const group of legendGroups.values()){
    const label=mcEl("button","legend-toggle");label.setAttribute("aria-pressed","true");
    label.addEventListener("click",()=>{if(!plot._mcApex)return;for(const name of group.names)plot._mcApex.toggleSeries(name);const visible=label.getAttribute("aria-pressed")!=="true";label.setAttribute("aria-pressed",String(visible));});
    const dot=mcEl("span","dot");dot.style.background=group.color;
    label.append(dot,mcEl("span","",group.label));key.append(label);
  }
  plot._mcLegend=key;
  // Node-only DOM checks cannot assert that a browser rendered a graph:
  // real Chromium tests below inspect the Apex-generated SVG and tooltips.
  if(typeof window==="undefined"||typeof document==="undefined"||!document.head)
    return;
  void mcEnsureApex().then(Chart=>{
    if(plot.isConnected===false)return;
    options.chart.events={...options.chart.events,
      mounted:()=>mcSchedulePlanAlignment(plot.getRootNode()),
      updated:()=>mcSchedulePlanAlignment(plot.getRootNode())};
    const chart=new Chart(plot,options);
    plot._mcApex=chart;
    return chart.render().then(()=>{
      if(plot._mcApex===chart&&plot.isConnected!==false)
        mcSchedulePlanAlignment(plot.getRootNode());
    }).catch(error=>{
      if(plot._mcApex!==chart)return;
      mcDisposeChart(plot);
      if(plot.isConnected===false)return;
      console.warn("MultiCharge chart render failed",error);
      plot.append(mcEl("p","plan-caution",mcTr("Unavailable")+" · "+mcTr("Refresh")));
    });
  }).catch(error=>{
    if(plot.isConnected!==false){
      console.warn("MultiCharge chart unavailable",error);
      plot.append(mcEl("p","plan-caution",mcTr("Unavailable")+" · "+mcTr("Refresh")));
    }
  });
}
function mcApexCommon(from,until,height,title,withPrice=false){
  const colors=["#7890aa","#478ab8","#18856d","#b78330"];
  return {
    chart:{id:title,type:"line",height,background:"transparent",
      fontFamily:"inherit",foreColor:"#687784",parentHeightOffset:0,
      animations:{enabled:false},toolbar:{show:true,tools:{
        download:true,selection:false,zoom:true,zoomin:true,zoomout:true,pan:false,reset:true
      }},zoom:{enabled:true,autoScaleYaxis:false},
      // Keep the same source/time truth across panels and stacked Lovelace cards.
      redrawOnParentResize:true,redrawOnWindowResize:true},
    theme:{mode:(typeof window!=="undefined"&&
      window.matchMedia?.("(prefers-color-scheme: dark)")?.matches)?"dark":"light"},
    colors,
    stroke:{curve:"straight",width:[2,2,2.8,1.8],dashArray:[5,2,0,5]},
    fill:{type:"solid",opacity:1},
    dataLabels:{enabled:false},
    markers:{size:0,hover:{size:5}},
    grid:{strokeDashArray:3,borderColor:"#8b97a62b",padding:{left:3,right:8}},
    xaxis:{type:"datetime",min:from,max:until,labels:{datetimeUTC:false},
      axisBorder:{show:false},axisTicks:{show:false}},
    yaxis:[{
      // Apex 3.49 uses the *visible* nonempty series count for its y-axis
      // matching. Explicitly group the three power series so adding a
      // separate price axis cannot index an absent series on sparse days.
      ...(withPrice?{seriesName:["Proposed","Accepted","Measured"]}:{}),
      title:{text:"Measured / proposed / accepted · kW"},
      min:0,decimalsInFloat:2,
      labels:{formatter:v=>Number(v).toFixed(1)}
    },...(withPrice?[{
      opposite:true,seriesName:"Reference price (EUR/kWh)",
      title:{text:"Price · EUR/kWh"},decimalsInFloat:4,
      labels:{formatter:v=>Number(v).toFixed(3)}
    }]:[])],
    tooltip:{shared:true,intersect:false,x:{format:"dd MMM HH:mm"},
      y:{formatter:(v,{seriesIndex})=>v===null||v===undefined?"Not measured":
        (withPrice&&seriesIndex===3?Number(v).toFixed(4)+" EUR/kWh":
          Number(v).toFixed(2)+" kW")}},
    legend:{show:false},
    noData:{text:"No qualified measurements / schedule for this period"}
  };
}
// Shared interval projection for both chart levels. Endpoints keep a single
// quarter visible; null breaks separate genuinely missing intervals.
function mcPlanDimension(data){
  const controller=data.configuration?.controller||{};
  const labels=controller.plan_label_mode||"both";
  return data.plan_view_dimension||(labels==="both"?(controller.plan_color_by||"vehicle"):labels);
}
function mcPlanOwnerColor(data,assetId,chargerId){
  const config=data.configuration||{};
  const byCharger=mcPlanDimension(data)==="charger";
  const color=mcOwnerColor(byCharger?"charger":"asset",byCharger?chargerId:assetId,
    config,data.plan_palette);
  return color.startsWith("var(")?"#757d87":color;
}
function mcPlanTickText(value,data){
  return new Date(Number(value)).toLocaleString(undefined,{
    timeZone:data.timezone||"UTC",day:"numeric",hour:"2-digit",minute:"2-digit",hourCycle:"h23"
  });
}
function mcPlanSeries(data,visibleChargers,rows,actuals,forecast,includeTotals=false,technical=true){
  if(!technical){
    // Accepted receipts can cover only part of a proposed quarter. Split at
    // all physical boundaries and select one authoritative interval per charger.
    // A finite accepted zero is evidence, not an absent receipt.
    const merged=[];
    for(const charger of visibleChargers){
      const candidates=rows.filter(row=>row.charger_id===charger.id&&
        (Number.isFinite(row.accepted_power_kw)||Number.isFinite(row.proposed_power_kw))&&
        Date.parse(row.end)>Date.parse(row.start));
      const boundaries=[...new Set(candidates.flatMap(row=>[Date.parse(row.start),Date.parse(row.end)]))].sort((a,b)=>a-b);
      for(let i=0;i<boundaries.length-1;i++){
        const start=boundaries[i],end=boundaries[i+1];
        const covering=candidates.filter(row=>Date.parse(row.start)<=start&&Date.parse(row.end)>=end);
        const accepted=covering.filter(row=>Number.isFinite(row.accepted_power_kw));
        const chosen=accepted.length?accepted:covering.filter(row=>Number.isFinite(row.proposed_power_kw));
        if(chosen.length!==1)continue;
        const row=chosen[0];
        merged.push({...row,start:new Date(start).toISOString(),end:new Date(end).toISOString(),proposed_power_kw:accepted.length?row.accepted_power_kw:row.proposed_power_kw,accepted_power_kw:null});
      }
    }
    rows=merged;
  }
  const from=Date.parse(data.start),until=Date.parse(data.end);
  const visible=new Set(visibleChargers.map(c=>c.id));
  const config=data.configuration||{};
  const labels=config.controller?.plan_label_mode||"both";
  const byCharger=mcPlanDimension(data)==="charger";
  const groups=new Map();
  // Backend-owned disjoint portions replace their physical parent only for
  // rendering; never plot or add the physical quarter twice.
  actuals=actuals.flatMap(row=>row.asset_portions?.length?
    row.asset_portions.map(part=>({...part,charger_id:row.charger_id})): [row]);
  for(const [source,key,status,index] of [
    [rows,"proposed_power_kw","Proposed",0],
    [rows,"accepted_power_kw","Accepted",1],
    [actuals,"actual_power_kw","Measured",2],
    [forecast,"indicative_power_kw","Indicative · not reserved",3]
  ]){
    for(const row of source){
      if(!visible.has(row.charger_id)||typeof row[key]!=="number"||
          !Number.isFinite(row[key])||row[key]<0)continue;
      const a=Date.parse(row.start),b=Date.parse(row.end);
      if(!Number.isFinite(a)||!Number.isFinite(b)||b<=a||b<=from||a>=until)continue;
      const assetId=index===2&&row.asset_provenance!=="confirmed_closed_session"?null:row.asset_id;
      const knownAsset=(config.assets||[]).find(a=>a.id===assetId);
      const knownCharger=(config.chargers||[]).find(c=>c.id===row.charger_id);
      const ownerKey=byCharger?"charger:"+row.charger_id:assetId?"asset:"+assetId:"unidentified";
      const ownerLabel=byCharger?(knownCharger?.name||row.charger_id):
        (knownAsset?.name||assetId||mcTr("Vehicle unknown"));
      const label=technical&&labels==="both"&&!data.plan_view_dimension?
        mcPlanName({...row,asset_id:assetId},config,labels):ownerLabel;
      const color=!byCharger&&!assetId?"#757d87":mcPlanOwnerColor(data,assetId,row.charger_id);
      const meterAverage=index===2&&row.quality==="measured_energy_delta";
      const id=JSON.stringify([index,row.charger_id,assetId,meterAverage]);
      const seriesLabel=meterAverage?"Meter-derived average":!technical&&index===0?"Planned":!technical&&index===2?"Actual":status;
      if(!groups.has(id))groups.set(id,{name:mcTr(seriesLabel)+" · "+label,color,index,chargerId:row.charger_id,ownerKey,ownerLabel:ownerLabel||label,intervals:new Map()});
      const g=groups.get(id);
      const x=Math.max(a,from),y=Math.min(b,until);
      if(!g.intervals.has(x))g.intervals.set(x,{start:x,end:y,power:row[key]});
    }
  }
  const ownerGroups=[...groups.values()];
  // Preserve aggregate known site power for simultaneous qualified loads.
  // Never total independent conditional alternatives or mix plan and actual.
  if(includeTotals)for(const [index,status] of [[0,"Proposed"],[1,"Accepted"],[2,"Measured"]]){
    const totals=new Map(),events=new Map(),active=new Map();
    for(const g of ownerGroups.filter(x=>x.index===index)){
      for(const q of g.intervals.values()){
        for(const [stamp,add] of [[q.start,true],[q.end,false]]){
          if(!events.has(stamp))events.set(stamp,[]);
          events.get(stamp).push({id:g.chargerId,add,q});
        }
      }
    }
    const boundaries=[...events.keys()].sort((a,b)=>a-b);
    for(let i=0;i<boundaries.length-1;i++){
      const stamp=boundaries[i],batch=events.get(stamp);
      for(const event of batch.filter(e=>!e.add)){
        const rows=active.get(event.id);
        rows?.delete(event.q);
        if(!rows?.size)active.delete(event.id);
      }
      for(const event of batch.filter(e=>e.add)){
        if(!active.has(event.id))active.set(event.id,new Set());
        active.get(event.id).add(event.q);
      }
      const total={start:stamp,end:boundaries[i+1],power:0,owners:new Set()};
      for(const [id,rows] of active){
        if(rows.size!==1)continue; // ambiguous overlap is not additional power
        total.power+=[...rows][0].power;total.owners.add(id);
      }
      if(total.owners.size)totals.set(stamp,total);
    }
    if([...totals.values()].some(q=>q.owners.size>1))
      ownerGroups.push({name:status+" · known site total",index:5,color:"#697582",intervals:totals});
  }
  const usedNames=new Set();
  return ownerGroups.map(g=>{
    const intervals=[...g.intervals.values()].sort((a,b)=>a.start-b.start);
    const points=[];
    for(let i=0;i<intervals.length;i++){
      const q=intervals[i];
      points.push({x:q.start,y:q.power},{x:q.end-1,y:q.power});
      if(intervals[i+1]?.start!==q.end)points.push({x:q.end,y:null});
    }
    const base=usedNames.has(g.name)&&technical&&labels==="both"&&!data.plan_view_dimension?g.name+" · "+((config.chargers||[]).find(c=>c.id===g.chargerId)?.name||mcTr("Unknown")):g.name;
    let name=base,ordinal=2;
    while(usedNames.has(name))name=base+" #"+ordinal++;
    usedNames.add(name);
    return {name,data:points,type:[0,2,3].includes(g.index)?"area":"line",
      color:g.color,index:g.index,ownerKey:g.ownerKey,ownerLabel:g.ownerLabel};
  });
}
function mcPlanChartOptions(data,series,height,title,price=null,technical=true){
  const from=Date.parse(data.start),until=Date.parse(data.end);
  const options=mcApexCommon(from,until,height,title,!!price);
  options.series=[...series,...(price?[price]:[])].map(({name,data,type})=>({name,data,type}));
  const all=[...series,...(price?[price]:[])];
  if(!technical)options._mcLegendOwners=series.map(s=>s.index===3?{key:"conditional:"+s.ownerKey,label:mcTr("Indicative")+" · "+s.ownerLabel}:{key:s.ownerKey,label:s.ownerLabel});
  options.colors=all.map(s=>s.color);
  options.stroke={curve:"stepline",width:all.map(s=>[2,2.5,2.5,2,1.8,1.8][s.index]),
    dashArray:all.map(s=>[0,0,0,5,0,2][s.index])};
  options.fill={type:"solid",opacity:all.map(s=>[.32,1,.72,.15,1,1][s.index])};
  // The view range selector is the sole zoom control; separate chart zoom
  // would misalign otherwise identical time axes and charging-window bars.
  options.chart.zoom={enabled:false};
  Object.assign(options.chart.toolbar.tools,{zoom:false,zoomin:false,zoomout:false,reset:false});
  options.xaxis={...options.xaxis,type:"numeric",tickAmount:4,decimalsInFloat:0,
    labels:{formatter:value=>mcPlanTickText(value,data)}};
  options.tooltip.x={formatter:value=>mcPlanTickText(value,data)};
  options.yaxis[0].title.text="";
  // Units are already visible in chart headings, legend and hover readback.
  // Avoid a second vertical title stealing scarce mobile plot width.
  if(price){
    options.yaxis[0].seriesName=series.map(s=>s.name);
    options.yaxis[1].seriesName=price.name;
    options.yaxis[1].title.text="";
    if(!series.length)options.yaxis=[options.yaxis[1]];
  }
  options.tooltip.shared=false;options.tooltip.intersect=false;
  options.tooltip.y.formatter=(v,{seriesIndex})=>v===null||v===undefined?"Not measured":
    Number(v).toFixed(all[seriesIndex]?.index===4?4:2)+
      (all[seriesIndex]?.index===4?" "+price.currency+"/kWh":" kW");
  options.annotations={xaxis:Date.now()>=from&&Date.now()<until?
    [{x:Math.floor(Date.now()/60000)*60000,borderColor:"#b86a44",label:{text:"Now"}}]:[]};
  return options;
}
function mcApexLane(data,charger,rows,actuals,forecast,technical=false){
  const plot=mcEl("div","chart");
  const series=mcPlanSeries(data,[charger],rows,actuals,forecast,false,technical);
  if(!series.length){
    plot.append(mcEl("p","muted small",mcTr("No qualified physical or planned power in this period")));
    return plot;
  }
  mcMountApex(plot,mcPlanChartOptions(data,series,190,"Charger "+charger.id,null,technical));
  const lane=mcEl("div");lane.append(plot);if(plot._mcLegend)lane.append(plot._mcLegend);return lane;
}
function mcCombinedChargingChart(data, visibleChargers, slots, actuals, forecast=[],technical=false,selectedGoal=null){
  const wrapper=mcEl("section","card combined-plan");
  wrapper.append(mcEl("h3","",mcTr("All charging · Power & price")));
  wrapper.append(mcEl("p","muted small",
    mcTr(technical?"Measured averages · confirmed ceilings · proposed estimates":"Actual and planned charging · reference price")));
  if(!technical)wrapper.append(mcEl("p","muted small",mcTr("Planned shows expected draw or the confirmed charging limit, not measured power.")));
  const from=Date.parse(data.start),until=Date.parse(data.end);
  if(!Number.isFinite(from)||!Number.isFinite(until)||until<=from){
    wrapper.append(mcEl("p","muted",mcTr("No qualified timeline")));return wrapper;
  }
  const count=Math.ceil((until-from)/900000);
  if(count>200||count<1){wrapper.append(mcEl("p","muted",mcTr("Unavailable")));return wrapper;}
  const visible=new Set(visibleChargers.map(c=>c.id));
  const buckets=Array.from({length:count},(_,i)=>({at:from+i*900000,price:null}));
  const series=mcPlanSeries(data,visibleChargers,slots,actuals,forecast,technical,technical);
  const quotes=(data.price_slots||[]).filter(x=>
    typeof x.price_per_kwh==="number"&&Number.isFinite(x.price_per_kwh)&&
    /^[A-Z]{3}$/.test(x.currency||""));
  const currency=[...new Set(quotes.map(x=>x.currency))];
  const basis=[...new Set(quotes.map(x=>x.basis||"unqualified"))];
  const priceReady=currency.length===1&&basis.length===1;
  if(priceReady)for(const item of buckets){
    const matched=quotes.filter(q=>Date.parse(q.start)<=item.at&&
      Date.parse(q.end)>=item.at+900000);
    if(matched.length===1)item.price=matched[0].price_per_kwh;
  }
  const validPrice=priceReady&&buckets.some(x=>x.price!==null);
  const price=validPrice?{name:"Reference price ("+currency[0]+"/kWh)",index:4,
    color:"#626c7d",type:"line",currency:currency[0],
    data:buckets.flatMap(q=>[{x:q.at,y:q.price},{x:Math.min(q.at+900000,until)-1,y:q.price}])}:null;
  const plot=mcEl("div","chart");
  if(series.length||price){
    const options=mcPlanChartOptions(data,series,310,"MultiCharge combined power and price",price,technical);
    const deadline=Date.parse(selectedGoal?.deadline);
    if(Number.isFinite(deadline)&&deadline>=from&&deadline<=until)
      options.annotations.xaxis.push({x:deadline,borderColor:"#b78330",strokeDashArray:4,
        label:{text:mcTr("Ready By")+" "+mcTime(selectedGoal.deadline,data.timezone)}});
    const cap=selectedGoal?.effective_price_cap;
    if(price&&Number.isFinite(cap)&&selectedGoal.price_currency===price.currency){
      const axis=options.yaxis.length-1,rate=mcPlanRate(cap,price.currency);
      options.annotations.yaxis=[{y:cap,yAxisIndex:axis,borderColor:"#b78330",strokeDashArray:4,
        label:{text:mcTr("Effective maximum price")+" "+rate}}];
      const rates=buckets.map(row=>row.price).filter(Number.isFinite);
      const min=Math.min(...rates),max=Math.max(...rates);
      if(cap<min)options.yaxis[axis].min=cap-Math.max(.01,(max-cap)*.05);
      if(cap>max)options.yaxis[axis].max=cap+Math.max(.01,(cap-min)*.05);
    }
    mcMountApex(plot,options);
  }
  else plot.append(mcEl("p","muted small",
    mcTr("No qualified physical or planned power in this period")));
  const axes=mcEl("div","row muted small chart-units");
  if(series.length)axes.append(mcEl("span","",mcTr("Power")+" (kW)"));
  if(validPrice)axes.append(mcEl("span","",mcTr("Tariff")+" ("+currency[0]+"/kWh)"));
  wrapper.append(axes,plot);if(plot._mcLegend)wrapper.append(plot._mcLegend);
  if(!technical)wrapper.append(mcEl("p","muted small",mcTr("Solid: actual charging · Shaded: planned charging")));
  if(validPrice)wrapper.append(mcEl("p","muted small",
    basis[0]+" · "+currency[0]+"/kWh · "+mcTr("reference price, not an invoice")));
  if(!validPrice)wrapper.append(mcEl("p","muted small",
    mcTr("Price unavailable · no price series is fabricated")));
  else if(buckets.some(q=>q.price===null))
    wrapper.append(mcEl("p","muted small",
      mcTr("Price intervals incomplete; missing periods are not zero")));
  const future=slots.filter(s=>visible.has(s.charger_id)&&
    Date.parse(s.start)>=Date.now()&&Number.isFinite(s.proposed_power_kw)&&
    s.proposed_power_kw>=0);
  if(future.length){
    const kwh=future.reduce((sum,row)=>sum+
      (Number.isFinite(row.proposed_energy_kwh)?
       row.proposed_energy_kwh:row.proposed_power_kw/4),0);
    wrapper.append(mcEl("p","small",mcTr("Still planned")+" · "+
      kwh.toFixed(2)+" kWh · "+
      new Set(future.map(x=>x.charger_id)).size+" "+
      mcTr("chargers")));
  }

  return wrapper;
}

const MC_OWNER_UX_LOCALES = {
  nl:{
    "Complete object settings & sources":"Alle instellingen en bronnen van dit object",
    "Identity & strategy":"Identiteit en laadstrategie",
    "Energy & tariff sources":"Energie- en tariefbronnen",
    "Vehicle identity & lifetime":"Voertuigidentiteit en geldigheid",
    "Goal & timing":"Laaddoel en tijdstip",
    "Price & charging decisions":"Prijs- en laadvoorkeuren",
    "Battery & source references":"Batterij- en broninstellingen",
    "Identity & ownership":"Identiteit en eigenaarschap",
    "Connection & meter sources":"Verbindingen en meetbronnen",
    "Electrical hardware & circuit":"Elektrische aansluiting en stroomkring",
    "Additional owner settings":"Overige objectinstellingen",
    "Read from Home Assistant configuration":"Afkomstig uit Home Assistant-configuratie",
    "configured fields":"ingestelde velden",
    "Missing values are not assumed":"Ontbrekende waarden worden niet ingevuld",
    "Not configured":"Niet ingesteld","Yes":"Ja","No":"Nee",
    "Original vehicle at session time":"Voertuig tijdens de laadsessie",
    "Anonymous charger-only session":"Anonieme laadpaalsessie",
    "Physical STOP confirmed":"Fysieke STOP bevestigd",
    "Session stop reason":"Reden einde laadsessie",
    "Active session goal":"Doel van actieve sessie",
    "Indicative budget used":"Indicatief verbruikt budget",
    "Budget measurement quality":"Kwaliteit budgetmeting",
    "Charger at session time":"Laadpaal tijdens de sessie",
    "Vehicle charging history":"Laadgeschiedenis voertuig",
    "No confirmed charging history":"Geen bevestigde laadgeschiedenis",
    "Completed":"Afgerond",
    "Physical control owner":"Fysieke bediening door",
    "Physically commissioned":"Fysiek in gebruik genomen",
    "External control (monitor only)":"Externe sturing (alleen bewaking)",
    "Physical Charger & verified sources":"Fysieke laadpaal en geverifieerde bronnen",
    "Site energy configuration":"Energie-instellingen van de locatie",
    "Solar source type":"Type zonnebron",
    "Grid meter direction":"Richting netmeter",
    "Solar source type (native)":"Type zonnebron instellen",
    "Grid meter direction (native)":"Richting netmeter instellen",
    "Select the required native meter before enabling this Solar mode":"Selecteer eerst de vereiste echte meter voor deze zonnemodus",
    "Qualified Solar intervals":"Geverifieerde zonne-intervalwaarden",
    "Measured grid export":"Gemeten netinjectie",
    "Measured solar surplus":"Gemeten zonne-overschot",
    "Import is positive":"Afname is positief",
    "Export is positive":"Injectie is positief",
    "Phase and wiring settings are changed through the native Controller options after physical verification":"Fase- en aansluitinstellingen pas je aan via Controller-opties na fysieke verificatie",
    "Site controller ID":"Identiteit laadcontroller",
    "Hardware source bindings and commissioning use the native Charger options":"Hardwarebronnen en inbedrijfstelling via de laadpaalopties",
    "Vehicle source mappings use the native Vehicle options":"Voertuigbronnen via de voertuigopties",
    "Site source configuration uses the native Controller/Energy options":"Energiebronnen via Controller/Energie-opties",
    "Object ID":"Object-ID","Name":"Naam","Type":"Type",
    "Assigned vehicle":"Toegewezen voertuig",
    "Simultaneous chargers":"Gelijktijdige laadpalen",
    "Site power ceiling":"Vermogenslimiet locatie",
    "Maximum per-phase current":"Maximumstroom per fase",
    "Plan labels":"Planlabels",
    "Colors represent":"Kleuren volgens",
    "Show unreserved forecast":"Niet-gereserveerde prognose tonen",
    "Future tariff interval source":"Bron toekomstige tarieven",
    "Current import price source":"Bron actuele afnameprijs",
    "Current export price source":"Bron actuele injectieprijs",
    "Solar interval source":"Bron zonne-intervalwaarden",
    "Solar strategy":"Zonnestrategie",
    "Solar production sensor":"Sensor zonneproductie",
    "Available solar surplus sensor":"Sensor beschikbaar zonne-overschot",
    "Home consumption sensor":"Sensor huisverbruik",
    "Grid import/export sensor":"Sensor netafname/injectie",
    "Grid sensor sign":"Tekenconventie netmeter",
    "Site capacity meter":"Meter locatievermogen",
    "Power envelope source":"Bron beschikbaar vermogensbereik",
    "Temporary guest":"Tijdelijke gast",
    "Guest expires":"Gast vervalt",
    "Timeline color":"Kleur laadplanning",
    "Battery target":"Doel batterijpercentage",
    "Extra energy goal":"Doel extra energie",
    "Charging duration goal":"Doel laadduur",
    "Indicative budget goal":"Indicatief laadbudget",
    "Budget currency":"Budgetvaluta",
    "One-time Ready By":"Eenmalig klaar om",
    "Ready By frequency":"Herhaling klaar-om",
    "Specific weekday Ready By times":"Klaartijden per weekdag",
    "Allowed charging time windows":"Toegestane laadvensters",
    "Earliest charging start":"Vroegste laadstart",
    "Expected connection time":"Verwachte aansluiting",
    "Require continuous charging":"Aaneengesloten laden verplicht",
    "Minimum battery priority":"Minimaal batterijpercentage",
    "Early low-battery trigger":"Start bij lage batterijstand",
    "Maximum price per kWh":"Maximumprijs per kWh",
    "Tariff currency":"Tariefvaluta",
    "Immediate low-price trigger":"Direct starten bij lage prijs",
    "Opportunistic strategy":"Opportunistische strategie",
    "Vehicle charging priority":"Laadprioriteit voertuig",
    "Battery SoC sensor":"Sensor batterijpercentage",
    "Battery freshness sensor":"Sensor actualiteit batterij",
    "Vehicle-native command":"Voertuigcommando",
    "Vehicle-native current setting":"Stroominstelling voertuig",
    "Usable battery capacity":"Bruikbare batterijcapaciteit",
    "Vehicle charging limit":"Laadlimiet voertuig",
    "Charging efficiency":"Laadrendement",
    "Physical command owner":"Eigenaar fysieke bediening",
    "Physical commissioning":"Fysieke inbedrijfstelling",
    "Native Charger control switch":"Schakelaar fysieke laadpaal",
    "Cable/connection sensor":"Sensor kabel/verbinding",
    "Connected sensor states":"Statuswaarden aangesloten",
    "Disconnected sensor states":"Statuswaarden losgekoppeld",
    "Actual Charger power meter":"Vermogensmeter laadpaal",
    "Cumulative Charger energy meter":"Energiemeter laadpaal",
    "Native session sensor":"Sensor laadsessie",
    "Current setpoint Number":"Instelbare laadstroom",
    "Actual current sensor":"Sensor werkelijke laadstroom",
    "Rated Charger power":"Nominaal laadvermogen",
    "Connected phase count":"Aantal aangesloten fasen",
    "Connected phases":"Aangesloten fasen",
    "Nominal voltage":"Nominale spanning",
    "Hardware minimum current":"Minimumstroom hardware",
    "Hardware maximum current":"Maximumstroom hardware",
    "Supported current step":"Stroomregelstap",
    "Fixed current when connected":"Vaste laadstroom",
    "Supply circuit":"Voedingskring",
    "Circuit breaker limit":"Maximale stroomkring",
    "Configured minimum charging power":"Ingesteld minimum laadvermogen",
    "Configured maximum charging power":"Ingesteld maximum laadvermogen",
    "indicative variable energy":"indicatieve variabele energie"
  },
  fr:{
    "Complete object settings & sources":"Tous les paramètres et sources de cet objet",
    "Identity & strategy":"Identité et stratégie",
    "Energy & tariff sources":"Sources d'énergie et de tarifs",
    "Vehicle identity & lifetime":"Identité et validité du véhicule",
    "Goal & timing":"Objectif et horaires",
    "Price & charging decisions":"Prix et décisions de charge",
    "Battery & source references":"Batterie et sources",
    "Identity & ownership":"Identité et responsabilité",
    "Connection & meter sources":"Connexions et capteurs",
    "Electrical hardware & circuit":"Installation électrique et circuit",
    "Additional owner settings":"Autres paramètres",
    "Not configured":"Non configuré","Yes":"Oui","No":"Non",
    "Physical control owner":"Responsable de la commande",
    "Physically commissioned":"Mis en service physiquement",
    "Original vehicle at session time":"Véhicule de la session d'origine",
    "Complete object settings & sources":"Tous les paramètres et sources"
  },
  de:{
    "Complete object settings & sources":"Alle Einstellungen und Quellen dieses Objekts",
    "Identity & strategy":"Identität und Strategie",
    "Energy & tariff sources":"Energie- und Tarifquellen",
    "Vehicle identity & lifetime":"Fahrzeugidentität und Gültigkeit",
    "Goal & timing":"Ladeziel und Zeiten",
    "Price & charging decisions":"Preis- und Ladeentscheidungen",
    "Battery & source references":"Batterie und Datenquellen",
    "Identity & ownership":"Identität und Zuständigkeit",
    "Connection & meter sources":"Verbindung und Messgeräte",
    "Electrical hardware & circuit":"Elektrik und Stromkreis",
    "Not configured":"Nicht konfiguriert","Yes":"Ja","No":"Nein"
  },
  es:{
    "Complete object settings & sources":"Todos los ajustes y fuentes del objeto",
    "Identity & strategy":"Identidad y estrategia",
    "Energy & tariff sources":"Fuentes de energía y tarifas",
    "Vehicle identity & lifetime":"Identidad y vigencia del vehículo",
    "Goal & timing":"Objetivo y horarios",
    "Price & charging decisions":"Decisiones de precio y carga",
    "Battery & source references":"Batería y fuentes",
    "Identity & ownership":"Identidad y titularidad",
    "Connection & meter sources":"Conexión y contadores",
    "Electrical hardware & circuit":"Instalación eléctrica y circuito",
    "Not configured":"Sin configurar","Yes":"Sí","No":"No"
  },
  da:{
    "Complete object settings & sources":"Alle indstillinger og kilder for objektet",
    "Identity & strategy":"Identitet og strategi",
    "Energy & tariff sources":"Energi- og priskilder",
    "Vehicle identity & lifetime":"Køretøjets identitet og gyldighed",
    "Goal & timing":"Mål og tidspunkt",
    "Price & charging decisions":"Pris- og ladevalg",
    "Battery & source references":"Batteri og kilder",
    "Identity & ownership":"Identitet og ejerskab",
    "Connection & meter sources":"Forbindelse og målere",
    "Electrical hardware & circuit":"Elektrisk udstyr og kredsløb",
    "Not configured":"Ikke konfigureret","Yes":"Ja","No":"Nej"
  },
  nb:{
    "Complete object settings & sources":"Alle innstillinger og kilder for objektet",
    "Identity & strategy":"Identitet og strategi",
    "Energy & tariff sources":"Energi- og priskilder",
    "Vehicle identity & lifetime":"Kjøretøyets identitet og gyldighet",
    "Goal & timing":"Mål og tidspunkt",
    "Price & charging decisions":"Pris- og ladevalg",
    "Battery & source references":"Batteri og kilder",
    "Identity & ownership":"Identitet og eierskap",
    "Connection & meter sources":"Tilkobling og målere",
    "Electrical hardware & circuit":"Elektrisk utstyr og kurs",
    "Not configured":"Ikke konfigurert","Yes":"Ja","No":"Nei"
  },
  sv:{
    "Complete object settings & sources":"Alla inställningar och källor för objektet",
    "Identity & strategy":"Identitet och strategi",
    "Energy & tariff sources":"Energi- och priskällor",
    "Vehicle identity & lifetime":"Fordonets identitet och giltighet",
    "Goal & timing":"Mål och tidpunkt",
    "Price & charging decisions":"Pris- och laddval",
    "Battery & source references":"Batteri och källor",
    "Identity & ownership":"Identitet och ägarskap",
    "Connection & meter sources":"Anslutning och mätare",
    "Electrical hardware & circuit":"Elutrustning och krets",
    "Not configured":"Inte konfigurerad","Yes":"Ja","No":"Nej"
  }
};
for(const [locale,entries] of Object.entries(MC_OWNER_UX_LOCALES))
  Object.assign(MC_TEXT[locale],entries);
for(const [locale,label] of Object.entries({"da":"Interval for effektregulering","de":"Leistungsregelintervall","en":"Power adjustment interval","es":"Intervalo de ajuste de potencia","fr":"Intervalle de régulation de puissance","nb":"Intervall for effektregulering","nl":"Interval vermogensregeling","sv":"Intervall för effektreglering"})){
  if(MC_TEXT[locale])MC_TEXT[locale]["Power adjustment interval"]=label;
}

for(const [locale,entries] of Object.entries({"nl":{"Site energy & technical details":"Energie en technische details","Chart options":"Grafiekopties","Planning details":"Planningsdetails","Cost details":"Kostendetails","Technical details":"Technische details","Actual and planned charging · reference price":"Werkelijk en gepland laden · referentieprijs","Solid: actual charging · Shaded: planned charging":"Vol: werkelijk laden · Licht: gepland laden","Actual and planned charging":"Werkelijk en gepland laden","Proposed / accepted / measured":"Voorgesteld / bevestigd / gemeten","Actual":"Werkelijk","Planned":"Gepland","Scheduled":"Gepland","Effective price":"Effectief tarief","Spot price":"Spotprijs","Variable reference price":"Variabele referentieprijs","External control (monitor only)":"Externe sturing (alleen bewaking)","Asset ID":"Voertuig-ID"},"fr":{"Site energy & technical details":"Énergie et détails techniques","Chart options":"Options du graphique","Planning details":"Détails du plan","Cost details":"Détails des coûts","Technical details":"Détails techniques","Actual and planned charging · reference price":"Recharge réelle et prévue · prix de référence","Solid: actual charging · Shaded: planned charging":"Plein : réel · Clair : prévu","Actual and planned charging":"Recharge réelle et prévue","Proposed / accepted / measured":"Proposé / accepté / mesuré","Actual":"Réel","Planned":"Prévu","Scheduled":"Planifié","Effective price":"Tarif effectif","Spot price":"Prix spot","Variable reference price":"Prix variable de référence","External control (monitor only)":"Commande externe (surveillance seule)","Asset ID":"Identifiant du véhicule"},"de":{"Site energy & technical details":"Energie und technische Details","Chart options":"Diagrammoptionen","Planning details":"Planungsdetails","Cost details":"Kostendetails","Technical details":"Technische Details","Actual and planned charging · reference price":"Tatsächliches und geplantes Laden · Referenzpreis","Solid: actual charging · Shaded: planned charging":"Voll: tatsächlich · Hell: geplant","Actual and planned charging":"Tatsächliches und geplantes Laden","Proposed / accepted / measured":"Vorgeschlagen / akzeptiert / gemessen","Actual":"Tatsächlich","Planned":"Geplant","Scheduled":"Geplant","Effective price":"Effektiver Tarif","Spot price":"Spotpreis","Variable reference price":"Variabler Referenzpreis","External control (monitor only)":"Externe Steuerung (nur Überwachung)","Asset ID":"Fahrzeug-ID"},"es":{"Site energy & technical details":"Energía y detalles técnicos","Chart options":"Opciones del gráfico","Planning details":"Detalles del plan","Cost details":"Detalles de costes","Technical details":"Detalles técnicos","Actual and planned charging · reference price":"Carga real y prevista · precio de referencia","Solid: actual charging · Shaded: planned charging":"Sólido: real · Claro: previsto","Actual and planned charging":"Carga real y prevista","Proposed / accepted / measured":"Propuesto / aceptado / medido","Actual":"Real","Planned":"Previsto","Scheduled":"Programado","Effective price":"Precio efectivo","Spot price":"Precio spot","Variable reference price":"Precio variable de referencia","External control (monitor only)":"Control externo (solo supervisión)","Asset ID":"ID del vehículo"},"da":{"Site energy & technical details":"Energi og tekniske detaljer","Chart options":"Diagramindstillinger","Planning details":"Plandetaljer","Cost details":"Omkostningsdetaljer","Technical details":"Tekniske detaljer","Actual and planned charging · reference price":"Faktisk og planlagt opladning · referencepris","Solid: actual charging · Shaded: planned charging":"Fyldt: faktisk · Lys: planlagt","Actual and planned charging":"Faktisk og planlagt opladning","Proposed / accepted / measured":"Foreslået / accepteret / målt","Actual":"Faktisk","Planned":"Planlagt","Scheduled":"Planlagt","Effective price":"Effektiv pris","Spot price":"Spotpris","Variable reference price":"Variabel referencepris","External control (monitor only)":"Ekstern styring (kun overvågning)","Asset ID":"Køretøjs-ID"},"nb":{"Site energy & technical details":"Energi og tekniske detaljer","Chart options":"Diagramvalg","Planning details":"Plandetaljer","Cost details":"Kostnadsdetaljer","Technical details":"Tekniske detaljer","Actual and planned charging · reference price":"Faktisk og planlagt lading · referansepris","Solid: actual charging · Shaded: planned charging":"Fylt: faktisk · Lys: planlagt","Actual and planned charging":"Faktisk og planlagt lading","Proposed / accepted / measured":"Foreslått / godkjent / målt","Actual":"Faktisk","Planned":"Planlagt","Scheduled":"Planlagt","Effective price":"Effektiv pris","Spot price":"Spotpris","Variable reference price":"Variabel referansepris","External control (monitor only)":"Ekstern styring (kun overvåking)","Asset ID":"Kjøretøy-ID"},"sv":{"Site energy & technical details":"Energi och tekniska detaljer","Chart options":"Diagramalternativ","Planning details":"Plandetaljer","Cost details":"Kostnadsdetaljer","Technical details":"Tekniska detaljer","Actual and planned charging · reference price":"Faktisk och planerad laddning · referenspris","Solid: actual charging · Shaded: planned charging":"Fylld: faktisk · Ljus: planerad","Actual and planned charging":"Faktisk och planerad laddning","Proposed / accepted / measured":"Föreslagen / accepterad / uppmätt","Actual":"Faktisk","Planned":"Planerad","Scheduled":"Planerad","Effective price":"Effektivt pris","Spot price":"Spotpris","Variable reference price":"Rörligt referenspris","External control (monitor only)":"Extern styrning (endast övervakning)","Asset ID":"Fordons-ID"}})) Object.assign(MC_TEXT[locale],entries);

// Resident intent strings share the existing localization table.
for(const [locale,entries] of Object.entries({"nl":{"Auto":"Auto","Manual":"Manueel","Available":"Beschikbaar","Energy today":"Energie vandaag","Duration unit":"Tijdseenheid","Time limit":"Tijdslimiet","Time limit (hours)":"Tijdslimiet (uren)","Until charging goal":"Tot laaddoel","Manual charging":"Manueel laden","Start manual charging":"Start manueel laden","Manual session active":"Manuele sessie actief","Session power limit (kW)":"Sessielimiet (kW)","Session ends no later than":"Sessie eindigt uiterlijk","Highest safe power":"Hoogste veilige vermogen","Manually stopped. Select Auto to restore automatic charging.":"Manueel gestopt. Kies Auto om automatisch laden te herstellen.","Configuration changed; reopen manual charging":"Configuratie gewijzigd; open manueel laden opnieuw","Asset settings":"Voertuiginstellingen","Charger settings":"Laadpuntinstellingen","Charging settings":"Laadinstellingen","Manual charging active":"Manueel laden actief"},"fr":{"Auto":"Auto","Manual":"Manuel","Available":"Disponible","Energy today":"Énergie aujourd’hui","Duration unit":"Unité de durée","Time limit":"Limite de durée","Time limit (hours)":"Limite de durée (heures)","Until charging goal":"Jusqu’à l’objectif","Manual charging":"Recharge manuelle","Start manual charging":"Démarrer la recharge manuelle","Manual session active":"Session manuelle active","Session power limit (kW)":"Limite de session (kW)","Session ends no later than":"Fin de session au plus tard","Highest safe power":"Puissance sûre maximale","Manually stopped. Select Auto to restore automatic charging.":"Arrêt manuel. Sélectionnez Auto pour rétablir la recharge automatique.","Configuration changed; reopen manual charging":"Configuration modifiée ; rouvrez la recharge manuelle","Asset settings":"Paramètres du véhicule","Charger settings":"Paramètres de la borne","Charging settings":"Paramètres de recharge","Manual charging active":"Recharge manuelle active"},"de":{"Auto":"Auto","Manual":"Manuell","Available":"Verfügbar","Energy today":"Energie heute","Duration unit":"Zeiteinheit","Time limit":"Zeitlimit","Time limit (hours)":"Zeitlimit (Stunden)","Until charging goal":"Bis zum Ladeziel","Manual charging":"Manuelles Laden","Start manual charging":"Manuelles Laden starten","Manual session active":"Manuelle Sitzung aktiv","Session power limit (kW)":"Sitzungslimit (kW)","Session ends no later than":"Sitzung endet spätestens","Highest safe power":"Höchste sichere Leistung","Manually stopped. Select Auto to restore automatic charging.":"Manuell gestoppt. Auto wählen, um automatisches Laden wiederherzustellen.","Configuration changed; reopen manual charging":"Konfiguration geändert; manuelles Laden erneut öffnen","Asset settings":"Fahrzeugeinstellungen","Charger settings":"Ladepunkteinstellungen","Charging settings":"Ladeeinstellungen","Manual charging active":"Manuelles Laden aktiv"},"es":{"Auto":"Auto","Manual":"Manual","Available":"Disponible","Energy today":"Energía hoy","Duration unit":"Unidad de tiempo","Time limit":"Límite de tiempo","Time limit (hours)":"Límite de tiempo (horas)","Until charging goal":"Hasta el objetivo de carga","Manual charging":"Carga manual","Start manual charging":"Iniciar carga manual","Manual session active":"Sesión manual activa","Session power limit (kW)":"Límite de sesión (kW)","Session ends no later than":"Fin de sesión como máximo","Highest safe power":"Potencia segura máxima","Manually stopped. Select Auto to restore automatic charging.":"Parada manual. Seleccione Auto para restaurar la carga automática.","Configuration changed; reopen manual charging":"Configuración modificada; vuelva a abrir la carga manual","Asset settings":"Ajustes del vehículo","Charger settings":"Ajustes del cargador","Charging settings":"Ajustes de carga","Manual charging active":"Carga manual activa"},"da":{"Auto":"Auto","Manual":"Manuel","Available":"Tilgængelig","Energy today":"Energi i dag","Duration unit":"Tidsenhed","Time limit":"Tidsgrænse","Time limit (hours)":"Tidsgrænse (timer)","Until charging goal":"Indtil lademålet","Manual charging":"Manuel opladning","Start manual charging":"Start manuel opladning","Manual session active":"Manuel session aktiv","Session power limit (kW)":"Sessionsgrænse (kW)","Session ends no later than":"Session slutter senest","Highest safe power":"Højeste sikre effekt","Manually stopped. Select Auto to restore automatic charging.":"Manuelt stoppet. Vælg Auto for at genoptage automatisk opladning.","Configuration changed; reopen manual charging":"Konfiguration ændret; åbn manuel opladning igen","Asset settings":"Køretøjsindstillinger","Charger settings":"Laderindstillinger","Charging settings":"Ladeindstillinger","Manual charging active":"Manuel opladning aktiv"},"nb":{"Auto":"Auto","Manual":"Manuell","Available":"Tilgjengelig","Energy today":"Energi i dag","Duration unit":"Tidsenhet","Time limit":"Tidsgrense","Time limit (hours)":"Tidsgrense (timer)","Until charging goal":"Til lademålet","Manual charging":"Manuell lading","Start manual charging":"Start manuell lading","Manual session active":"Manuell økt aktiv","Session power limit (kW)":"Øktgrense (kW)","Session ends no later than":"Økten slutter senest","Highest safe power":"Høyeste sikre effekt","Manually stopped. Select Auto to restore automatic charging.":"Manuelt stoppet. Velg Auto for å gjenoppta automatisk lading.","Configuration changed; reopen manual charging":"Konfigurasjonen er endret; åpne manuell lading på nytt","Asset settings":"Kjøretøyinnstillinger","Charger settings":"Laderinnstillinger","Charging settings":"Ladeinnstillinger","Manual charging active":"Manuell lading aktiv"},"sv":{"Auto":"Auto","Manual":"Manuell","Available":"Tillgänglig","Energy today":"Energi idag","Duration unit":"Tidsenhet","Time limit":"Tidsgräns","Time limit (hours)":"Tidsgräns (timmar)","Until charging goal":"Till laddmålet","Manual charging":"Manuell laddning","Start manual charging":"Starta manuell laddning","Manual session active":"Manuell session aktiv","Session power limit (kW)":"Sessionsgräns (kW)","Session ends no later than":"Sessionen slutar senast","Highest safe power":"Högsta säkra effekt","Manually stopped. Select Auto to restore automatic charging.":"Manuellt stoppad. Välj Auto för att återställa automatisk laddning.","Configuration changed; reopen manual charging":"Konfigurationen har ändrats; öppna manuell laddning igen","Asset settings":"Fordonsinställningar","Charger settings":"Laddarinställningar","Charging settings":"Laddningsinställningar","Manual charging active":"Manuell laddning aktiv"}})) Object.assign(MC_TEXT[locale],entries);
MC_REASONS.MANUAL_CHARGING_ACTIVE="Manual charging active";
for(const [locale,label] of Object.entries({"nl":"Laadhistoriek","fr":"Historique de recharge","de":"Ladeverlauf","es":"Historial de carga","da":"Opladningshistorik","nb":"Ladehistorikk","sv":"Laddhistorik"}))MC_TEXT[locale]["Charging history"]=label;
for(const [locale,entries] of Object.entries({"nl":{"Manual charging overrides the local strategy; safety limits remain active.":"Manueel laden overschrijft de lokale strategie; veiligheidslimieten blijven actief.","Stop charging before changing the manual session.":"Stop het laden voordat je de manuele sessie wijzigt."},"fr":{"Manual charging overrides the local strategy; safety limits remain active.":"La recharge manuelle remplace la stratégie locale ; les limites de sécurité restent actives.","Stop charging before changing the manual session.":"Arrêtez la recharge avant de modifier la session manuelle."},"de":{"Manual charging overrides the local strategy; safety limits remain active.":"Manuelles Laden übersteuert die lokale Strategie; Sicherheitsgrenzen bleiben aktiv.","Stop charging before changing the manual session.":"Laden stoppen, bevor die manuelle Sitzung geändert wird."},"es":{"Manual charging overrides the local strategy; safety limits remain active.":"La carga manual sustituye la estrategia local; los límites de seguridad siguen activos.","Stop charging before changing the manual session.":"Detenga la carga antes de cambiar la sesión manual."},"da":{"Manual charging overrides the local strategy; safety limits remain active.":"Manuel opladning tilsidesætter den lokale strategi; sikkerhedsgrænserne forbliver aktive.","Stop charging before changing the manual session.":"Stop opladningen, før den manuelle session ændres."},"nb":{"Manual charging overrides the local strategy; safety limits remain active.":"Manuell lading overstyrer lokal strategi; sikkerhetsgrensene forblir aktive.","Stop charging before changing the manual session.":"Stopp lading før den manuelle økten endres."},"sv":{"Manual charging overrides the local strategy; safety limits remain active.":"Manuell laddning åsidosätter lokal strategi; säkerhetsgränserna är fortsatt aktiva.","Stop charging before changing the manual session.":"Stoppa laddningen innan den manuella sessionen ändras."}})) Object.assign(MC_TEXT[locale],entries);

// A schema-aligned read-only projection of the ONE persisted Config Entry.
// Native entity controls and Options Flow below stay the only real writers.
const MC_OWNER_GROUPS = {
  controller: [
    ["Charging site",["id","name"]],
    ["Charging strategy",["mode"]],
    ["Safety & limits",["max_parallel","max_power_kw","power_adjustment_interval_minutes","phase_limits_a"]],
    ["Dashboard preferences",["plan_label_mode","plan_color_by","show_indicative_forecast"]],
    ["Sources & bindings",[
      "price_entity","current_price_entity","export_price_entity",
      "solar_entity","solar_source_kind","solar_power_entity",
      "solar_surplus_entity","home_power_entity","grid_power_entity",
      "grid_power_direction","site_power_entity","binding_entity"
    ]]
  ],
  asset: [
    ["Vehicle identity & lifetime",[
      "id","name","kind","temporary","expires_at","plan_color","resident_access"
    ]],
    ["Goal & timing",[
      "target_soc","requested_kwh","requested_duration_minutes",
      "requested_budget_amount","requested_budget_currency",
      "ready_by","ready_by_repeat","ready_by_weekdays",
      "charging_windows","earliest_start_at","expected_connection_at"
    ]],
    ["Price & charging decisions",[
      "continuous_charging","maintain_soc_until_ready_by","minimum_soc_pct","low_soc_trigger_pct",
      "maximum_price_per_kwh","price_currency","low_price_trigger_per_kwh",
      "opportunistic_kind","opportunistic_level_pct","priority"
    ]],
    ["Battery & source references",[
      "soc_entity","soc_stale_entity",
      "vehicle_control_entity","vehicle_current_entity",
      "capacity_kwh","max_charge_kw","charge_efficiency"
    ]]
  ],
  charger: [
    ["Identity & ownership",[
      "id","name","kind","asset","plan_color",
      "control_owner","resident_access"
    ]],
    ["Connection & meter sources",[
      "control_entity","connected_entity","connected_states",
      "disconnected_states","power_entity","energy_entity",
      "session_entity","current_control_entity","current_readback_entity"
    ]],
    ["Electrical hardware & circuit",[
      "rated_power_kw","phase_count","phase_ids","voltage_v",
      "min_current_a","max_current_a","current_step_a","fixed_current_a",
      "circuit_id","circuit_limit_a","min_charging_power_kw",
      "max_charging_power_kw"
    ]]
  ]
};
const MC_OWNER_NAMES = {
  id:"Object ID",name:"Name",kind:"Type",asset:"Assigned vehicle",dedicated_asset_id:"Fixed vehicle assignment",
  mode:"Charging mode",max_parallel:"Simultaneous chargers",
  max_power_kw:"Site power ceiling",phase_limits_a:"Maximum per-phase current",
  power_adjustment_interval_minutes:"Power adjustment interval",
  plan_label_mode:"Plan labels",plan_color_by:"Colors represent",
  show_indicative_forecast:"Show unreserved forecast",
  price_entity:"Future tariff interval source",
  current_price_entity:"Current import price source",
  export_price_entity:"Current export price source",
  solar_entity:"Solar interval source",solar_source_kind:"Solar strategy",
  solar_power_entity:"Solar production sensor",
  solar_surplus_entity:"Available solar surplus sensor",
  home_power_entity:"Home consumption sensor",
  grid_power_entity:"Grid import/export sensor",
  grid_power_direction:"Grid sensor sign",
  site_power_entity:"Site capacity meter",
  binding_entity:"Power envelope source",
  temporary:"Temporary guest",expires_at:"Guest expires",
  plan_color:"Timeline color",target_soc:"Battery target",
  requested_kwh:"Extra energy goal",
  requested_duration_minutes:"Charging duration goal",
  requested_budget_amount:"Indicative budget goal",
  requested_budget_currency:"Budget currency",
  ready_by:"One-time Ready By",
  ready_by_repeat:"Ready By frequency",
  ready_by_weekdays:"Specific weekday Ready By times",
  charging_windows:"Allowed charging time windows",
  earliest_start_at:"Earliest charging start",
  expected_connection_at:"Expected connection time",
  continuous_charging:"Require continuous charging",
  maintain_soc_until_ready_by:"Maintain SoC until Ready By",
  minimum_soc_pct:"Minimum battery priority",
  low_soc_trigger_pct:"Early low-battery trigger",
  maximum_price_per_kwh:"Maximum price per kWh",
  price_currency:"Tariff currency",
  low_price_trigger_per_kwh:"Immediate low-price trigger",
  opportunistic_kind:"Opportunistic strategy",
  opportunistic_level_pct:"Opportunistic percentage",
  priority:"Vehicle charging priority",
  soc_entity:"Battery SoC sensor",
  soc_stale_entity:"Battery freshness sensor",
  vehicle_control_entity:"Vehicle-native command",
  vehicle_current_entity:"Vehicle-native current setting",
  capacity_kwh:"Usable battery capacity",
  max_charge_kw:"Vehicle charging limit",
  charge_efficiency:"Charging efficiency",
  control_owner:"Activation",resident_access:"Resident access",
  physical_commissioned:"Physical commissioning",
  control_entity:"Native Charger control switch",
  connected_entity:"Cable/connection sensor",
  connected_states:"Connected sensor states",
  disconnected_states:"Disconnected sensor states",
  power_entity:"Actual Charger power meter",
  energy_entity:"Cumulative Charger energy meter",
  session_entity:"Native session sensor",
  current_control_entity:"Current setpoint Number",
  current_readback_entity:"Actual current sensor",
  rated_power_kw:"Rated Charger power",
  phase_count:"Connected phase count",
  phase_ids:"Connected phases",voltage_v:"Nominal voltage",
  min_current_a:"Hardware minimum current",
  max_current_a:"Hardware maximum current",
  current_step_a:"Supported current step",
  fixed_current_a:"Fixed current when connected",
  circuit_id:"Supply circuit",circuit_limit_a:"Circuit breaker limit",
  min_charging_power_kw:"Configured minimum charging power",
  max_charging_power_kw:"Configured maximum charging power"
};
const MC_OWNER_UNITS={
  max_power_kw:" kW",rated_power_kw:" kW",max_charge_kw:" kW",
  power_adjustment_interval_minutes:" min",
  min_charging_power_kw:" kW",max_charging_power_kw:" kW",
  capacity_kwh:" kWh",requested_kwh:" kWh",
  requested_duration_minutes:" min",maximum_price_per_kwh:" /kWh",
  low_price_trigger_per_kwh:" /kWh",min_current_a:" A",
  max_current_a:" A",fixed_current_a:" A",current_step_a:" A",
  circuit_limit_a:" A",voltage_v:" V",target_soc:"%",
  minimum_soc_pct:"%",low_soc_trigger_pct:"%",opportunistic_level_pct:"%"
};

const MC_EDIT_NUMBERS=new Set([
  "max_parallel","max_power_kw","power_adjustment_interval_minutes","target_soc","requested_kwh",
  "requested_duration_minutes","requested_budget_amount","minimum_soc_pct",
  "maximum_price_per_kwh","low_price_trigger_per_kwh","low_soc_trigger_pct",
  "opportunistic_level_pct","priority","capacity_kwh","max_charge_kw",
  "charge_efficiency","rated_power_kw","phase_count","voltage_v",
  "min_current_a","max_current_a","current_step_a","fixed_current_a",
  "circuit_limit_a","min_charging_power_kw","max_charging_power_kw"
]);
const MC_EDIT_BOOLEAN=new Set(["temporary","continuous_charging","maintain_soc_until_ready_by","show_indicative_forecast"]);
const MC_EDIT_DATES=new Set(["ready_by","expires_at","earliest_start_at","expected_connection_at"]);
const MC_EDIT_ENUM={
  control_owner:["external","multicharge"],
  resident_access:["admin_only","ha_permissions"],
  mode:["Automatic","Solar","Economy","Ready By","Force Charge","Off"],
  plan_label_mode:["vehicle","charger","both"],
  plan_color_by:["vehicle","charger"],
  solar_source_kind:["none","intervals","grid_export","direct_surplus"],
  grid_power_direction:["import_positive","export_positive"],
  ready_by_repeat:["none","daily","weekly","specific_days"],
  opportunistic_kind:["off","type1","type2"],
  phase_count:["1","2","3"]
};
const MC_EDIT_SOURCE_DOMAINS={
  control_entity:["switch"],current_control_entity:["number"],
  current_readback_entity:["sensor"],connected_entity:["sensor","binary_sensor"],
  power_entity:["sensor"],energy_entity:["sensor"],session_entity:["sensor","binary_sensor"],
  soc_entity:["sensor"],soc_stale_entity:["binary_sensor"],
  vehicle_control_entity:["switch"],vehicle_current_entity:["number"]
};
for(const key of [
 "price_entity","current_price_entity","export_price_entity",
 "solar_entity","solar_power_entity","solar_surplus_entity",
 "home_power_entity","grid_power_entity","site_power_entity","binding_entity"
])MC_EDIT_SOURCE_DOMAINS[key]=["sensor"];
const MC_DAYS=["mon","tue","wed","thu","fri","sat","sun"];
// Exact native entity fields; protective STOP remains administrator-only.
const MC_CHARGE_FIELDS=Object.freeze({
  manual_start:"start",manual_adjust:"start",manual_stop:"manual_stop",
  auto:"auto",stop:"stop",pause:"pause",resume:"resume"
});

function mcAssetGoalText(a){
  if(a.requested_budget_amount!==undefined)
    return a.requested_budget_amount+" "+(a.requested_budget_currency||"EUR")+
      " · "+mcTr("indicative variable energy");
  if(a.requested_duration_minutes!==undefined)
    return a.requested_duration_minutes+" "+mcTr("minutes");
  if(a.requested_kwh!==undefined)return a.requested_kwh+" kWh";
  if(a.target_soc!==undefined)return a.target_soc+"%";
  return mcTr("Not set");
}
const MC_PRICE_BASIS_LABELS={effective:"Effective price",spot:"Spot price",variable_reference:"Variable reference price"};
function mcPriceBasis(basis){
  return mcTr(MC_PRICE_BASIS_LABELS[basis]||basis||"Unknown");
}
// Format only qualified monetary evidence; never infer a cap from a slot.
function mcCurrency(value,currency,options={}){
  return Number.isFinite(value)&&/^[A-Z]{3}$/.test(currency||"")?
    new Intl.NumberFormat(undefined,{style:"currency",currency,...options}).format(value):null;
}
function mcPlanRate(value,currency){
  const formatted=mcCurrency(value,currency,{minimumFractionDigits:2,maximumFractionDigits:4});
  return formatted===null?null:formatted+"/kWh";
}
for(const [locale,labels] of Object.entries({
  nl:["Laadplan dekt doel niet bij max.","Effectieve maximumprijs","Geplande laadenergie"],
  fr:["Objectif non couvert au maximum de","Prix maximal effectif","Énergie prévue"],
  da:["Mål ikke dækket ved maks.","Effektiv maksimalpris","Planlagt ladeenergi"],
  nb:["Mål ikke dekket ved maks.","Effektiv maksimalpris","Planlagt ladeenergi"],
  sv:["Målet täcks inte vid max","Effektivt maxpris","Planerad laddenergi"],
  de:["Ladeplan deckt Ziel nicht bei max.","Wirksamer Höchstpreis","Geplante Ladeenergie"],
  es:["Objetivo no cubierto con máx.","Precio máximo efectivo","Energía de carga prevista"]
}))Object.assign(MC_TEXT[locale],Object.fromEntries(["Goal not covered at max.","Effective maximum price","Planned charging energy"].map((key,i)=>[key,labels[i]])));
for(const [locale,labels] of Object.entries({
  nl:["Minimum planningsvermogen","Maximaal gereserveerd vermogen","Negatieve prijs","Deadlineherstel"],
  fr:["Puissance minimale de planification","Puissance maximale réservée","Prix négatif","Rattrapage de l’échéance"],
  da:["Minimum planlægningseffekt","Maksimal reserveret effekt","Negativ pris","Indhentning før frist"],
  nb:["Minste planleggingseffekt","Maksimal reservert effekt","Negativ pris","Innhenting før frist"],
  sv:["Minsta planeringseffekt","Maximal reserverad effekt","Negativt pris","Återhämtning före tidsgräns"],
  de:["Mindestplanungsleistung","Maximal reservierte Leistung","Negativer Preis","Aufholen bis zur Frist"],
  es:["Potencia mínima de planificación","Potencia máxima reservada","Precio negativo","Recuperación del plazo"]
}))for(const [i,key] of ["Minimum planning power","Maximum reserved power","Negative tariff","Deadline recovery"].entries())MC_TEXT[locale][key]=labels[i];
for(const [locale,labels] of Object.entries({
  nl:["Dashboardvoorkeuren","Gegevenskwaliteit","Laadsessies","Geen prijsgrens"],
  fr:["Préférences d’affichage","Qualité des données","Sessions de recharge","Sans limite de prix"],
  da:["Visningsindstillinger","Datakvalitet","Ladesessioner","Ingen prisgrænse"],
  nb:["Visningsinnstillinger","Datakvalitet","Ladeøkter","Ingen prisgrense"],
  sv:["Visningsinställningar","Datakvalitet","Laddsessioner","Ingen prisgräns"],
  de:["Anzeigeeinstellungen","Datenqualität","Ladesitzungen","Keine Preisgrenze"],
  es:["Preferencias de pantalla","Calidad de datos","Sesiones de carga","Sin límite de precio"]
}))for(const [i,key] of ["Dashboard preferences","Data quality","Charging sessions","No price limit"].entries())MC_TEXT[locale][key]=labels[i];
for(const [locale,labels] of Object.entries({
  nl:["Doel bereikt","Doel haalbaar vóór de deadline","Doel ingepland","Huidig laadplan dekt het doel niet","Doel niet te beoordelen","Prognosebron","Prijsbasis van de prognose","Vereist"],
  fr:["Objectif atteint","Objectif réalisable avant l’échéance","Objectif planifié","Le plan actuel ne couvre pas l’objectif","Objectif impossible à évaluer","Source de la prévision","Base tarifaire de la prévision","Requis"],
  da:["Mål nået","Mål kan nås inden fristen","Mål planlagt","Den aktuelle plan dækker ikke målet","Målet kan ikke vurderes","Prognosekilde","Prognosens prisgrundlag","Påkrævet"],
  nb:["Mål nådd","Målet kan nås innen fristen","Mål planlagt","Gjeldende plan dekker ikke målet","Målet kan ikke vurderes","Prognosekilde","Prognosens prisgrunnlag","Påkrevd"],
  sv:["Målet nått","Målet kan nås före tidsgränsen","Målet planerat","Den aktuella planen täcker inte målet","Målet kan inte bedömas","Prognoskälla","Prognosens prisgrundlag","Krävs"],
  de:["Ziel erreicht","Ziel bis zur Frist erreichbar","Ziel eingeplant","Der aktuelle Ladeplan deckt das Ziel nicht ab","Ziel nicht bewertbar","Prognosequelle","Preisbasis der Prognose","Erforderlich"],
  es:["Objetivo alcanzado","Objetivo alcanzable antes del plazo","Objetivo planificado","El plan actual no cubre el objetivo","No se puede evaluar el objetivo","Fuente de la previsión","Base tarifaria de la previsión","Necesario"]
}))for(const [i,key] of ["Goal reached","Goal achievable by deadline","Goal planned","Goal not covered by current plan","Cannot assess goal","Forecast source","Forecast price basis","Required"].entries())MC_TEXT[locale][key]=labels[i];
for(const [locale,labels] of Object.entries({
  nl:["SoC behouden tot klaar-om","Prognose-intervallen","Prijzen beschikbaar tot","Capaciteit","Aaneengesloten laden verplicht","Minimaal batterijpercentage","Start bij lage batterijstand","Direct starten bij lage prijs","Opportunistische strategie","Laadprioriteit voertuig"],
  fr:["Maintenir le SoC jusqu’au départ","Intervalles prévus","Prix disponibles jusqu’au","Capacité","Recharge continue requise","Priorité batterie minimale","Déclenchement batterie faible","Déclenchement prix bas","Stratégie opportuniste","Priorité de recharge du véhicule"],
  da:["Bevar SoC indtil klar til","Prognoseintervaller","Priser tilgængelige indtil","Kapacitet","Kræv sammenhængende opladning","Min. batteriprioritet","Start ved lav batteristand","Start ved lav pris","Opportunistisk strategi","Køretøjets ladeprioritet"],
  nb:["Behold SoC til klar innen","Prognoseintervaller","Priser tilgjengelige til","Kapasitet","Krev sammenhengende lading","Min. batteriprioritet","Start ved lav batteristand","Start ved lav pris","Opportunistisk strategi","Kjøretøyets ladeprioritet"],
  sv:["Behåll SoC till klar senast","Prognosintervall","Priser tillgängliga till","Kapacitet","Kräv sammanhängande laddning","Min. batteriprioritet","Start vid låg batterinivå","Start vid lågt pris","Opportunistisk strategi","Fordonets laddprioritet"],
  de:["SoC bis zur Abfahrtszeit halten","Prognoseintervalle","Preise verfügbar bis","Kapazität","Durchgehendes Laden erforderlich","Mindestakkuladestand-Priorität","Start bei niedrigem Akkustand","Start bei niedrigem Preis","Opportunistische Strategie","Fahrzeug-Ladepriorität"],
  es:["Mantener SoC hasta la hora límite","Intervalos previstos","Precios disponibles hasta","Capacidad","Carga continua requerida","Prioridad de batería mínima","Inicio por batería baja","Inicio por precio bajo","Estrategia oportunista","Prioridad de carga del vehículo"]
}))for(const [i,key] of ["Maintain SoC until Ready By","Forecast intervals","Prices available until","Capacity","Require continuous charging","Minimum battery priority","Early low-battery trigger","Immediate low-price trigger","Opportunistic strategy","Vehicle charging priority"].entries())MC_TEXT[locale][key]=labels[i];
for(const [locale,labels] of Object.entries({
  nl:["Bedrijfsstroombereik","Aangesloten fasen","Voedingskring","Kringlimiet","Vaste stroom bij aansluiting","Aantal aangesloten fasen","Nominale spanning"],
  fr:["Plage de courant de fonctionnement","Phases raccordées","Circuit d’alimentation","Limite du circuit","Courant fixe à la connexion","Nombre de phases raccordées","Tension nominale"],
  da:["Driftsstrømområde","Tilsluttede faser","Forsyningskreds","Kredsgrænse","Fast strøm ved tilslutning","Antal tilsluttede faser","Nominel spænding"],
  nb:["Driftsstrømområde","Tilkoblede faser","Forsyningskrets","Kretsgrense","Fast strøm ved tilkobling","Antall tilkoblede faser","Nominell spenning"],
  sv:["Driftströmsområde","Anslutna faser","Matningskrets","Kretsgräns","Fast ström vid anslutning","Antal anslutna faser","Nominell spänning"],
  de:["Betriebsstrombereich","Angeschlossene Phasen","Versorgungsstromkreis","Stromkreisgrenze","Fester Strom bei Anschluss","Anzahl angeschlossener Phasen","Nennspannung"],
  es:["Rango de corriente de funcionamiento","Fases conectadas","Circuito de alimentación","Límite del circuito","Corriente fija al conectar","Número de fases conectadas","Tensión nominal"]
}))for(const [i,key] of ["Operating current range","Connected phases","Supply circuit","Circuit breaker limit","Fixed current when connected","Connected phase count","Nominal voltage"].entries())MC_TEXT[locale][key]=labels[i];
for(const [locale,labels] of Object.entries({
  nl:["Geplande laadkosten","Indicatieve laadkosten"],
  fr:["Coût de recharge prévu","Coût de recharge indicatif"],
  da:["Planlagt ladeomkostning","Vejledende ladeomkostning"],
  nb:["Planlagt ladekostnad","Indikativ ladekostnad"],
  sv:["Planerad laddkostnad","Indikativ laddkostnad"],
  de:["Geplante Ladekosten","Indikative Ladekosten"],
  es:["Coste de carga previsto","Coste de carga indicativo"]
}))for(const [i,key] of ["Planned charging cost","Indicative charging cost"].entries())MC_TEXT[locale][key]=labels[i];
for(const [locale,labels] of Object.entries({
  nl:["Toegang bewoners","Alleen beheerders","Toegestaan via Home Assistant-rechten"],
  fr:["Accès des résidents","Administrateurs uniquement","Autorisé par les permissions Home Assistant"],
  da:["Beboeradgang","Kun administratorer","Tilladt via Home Assistant-rettigheder"],
  nb:["Beboertilgang","Bare administratorer","Tillatt via Home Assistant-rettigheter"],
  sv:["Boendeåtkomst","Endast administratörer","Tillåtet via Home Assistant-behörigheter"],
  de:["Bewohnerzugriff","Nur Administratoren","Über Home Assistant-Berechtigungen erlaubt"],
  es:["Acceso de residentes","Solo administradores","Permitido por permisos de Home Assistant"]
}))for(const [i,key] of ["Resident access","Administrators only","Allowed by Home Assistant permissions"].entries())MC_TEXT[locale][key]=labels[i];
function mcOwnerReadValue(value,field,timeZone){
  if(field==="control_owner")return mcTr(value==="multicharge"?"Active":"Inactive");
  if(field==="resident_access")return mcTr(value==="ha_permissions"?"Allowed by Home Assistant permissions":"Administrators only");
  if(value===undefined||value===null||value==="")return mcTr("Not configured");
  if(field==="plan_label_mode")return mcTr(({vehicle:"Vehicle",charger:"Charger",both:"Vehicle + Charger"})[value]||value);
  if(field==="plan_color_by")return mcTr(({vehicle:"Vehicle",charger:"Charger"})[value]||value);
  if(field==="show_indicative_forecast")return mcTr(value?"Show (not reserved)":"Hide");
  if(typeof value==="boolean")return mcTr(value?"Yes":"No");
  if(Array.isArray(value))return value.length?value.join(", "):mcTr("Not configured");
  if(typeof value==="object"){
    const pairs=Object.entries(value);
    if(!pairs.length)return mcTr("Not configured");
    return pairs.map(([key,v])=>{
      const detail=typeof v==="object"&&v!==null?
        (v.start&&v.end?v.start+"–"+v.end:
          Object.entries(v).map(([a,b])=>a+": "+b).join(", ")):
        String(v);
      return key.toUpperCase()+": "+detail;
    }).join(" · ");
  }
  if(/^(ready_by|earliest_start_at|expected_connection_at|expires_at)$/.test(field))
    return mcTime(value,timeZone);
  const unit=MC_OWNER_UNITS[field]||"";
  return String(value)+unit;
}

class RobotixMultiChargeCard extends HTMLElement {
  constructor(){
    super();
    this.attachShadow({mode:"open"});
    // User input belongs to the existing DOM until an explicit action.
    // A HA sensor/plan refresh is never permission to unmount a text field.
    this._unsavedInput=false;
    this._liveUpdates=[];
    this.shadowRoot.addEventListener("input",event=>{
      const tag=String(event?.target?.tagName||"").toUpperCase();
      if(["INPUT","SELECT","TEXTAREA"].includes(tag)&&
          event.target?.getAttribute?.("data-mc-view-select")==null)this._unsavedInput=true;
    },true);
    this._tab="Overview";
    this._day="today";
    this._filter="";
    this._preferenceKey=null;
    this._detailLevel="Basic";
    this._restoredFilter=null;
    this._noEntry=false;
    this._open="";
    this._folds={}; // disclosure-only UI state; never configuration or charging truth
    this._financeView={period:"today",group:"total",owner:""}; // one read-only analytical workspace
    this._settingsOpen="";
    this._data=null;
    this._error="";
    this._last=0;
    this._loading=false;
    this._commandPending={}; // per-Charger in-flight commands, not physical state
    this._latestCommand={};
    this._commandFeedback={};
    // Local, unsubmitted form values only; not an execution or settings store.
    this._manualDrafts={};
    this._manualEditor="";
    this._calendarDrafts={};
    this._batteryDrafts={};
    this._batteryEditor="";
    this._windowsOpen="";
    this._settingsBusy=false;
    this._settingsFeedback=null;
    this._pendingSettings=null;
    this._assetEditor="";
    this._assignmentEditor="";
    this._goalDrafts={};
    this._goalEditor=""; // one visible novice goal form at a time
    this._scheduleEditor="";
    this._focusAsset="";
    this._fieldSequence=0;
    this._refreshTimer=null;
    this._refreshPending=false;
    this._displayRefreshPending=false;
    this._detached=false;
    this._viewEpoch=0;
    this._watchedData=null;
    this._watchedIds=[];
    this._historyFetchedAt=0;
    this._historyKey="";
    this._historyPending=null;
    this._queryScope="";
    this._snapshotDay=null;
    this._pendingNative=null;
    this._editingField="";
    this._confirmDelete="";
    this._createCharger=false;
    this._yamlEditorOpen=false;
    this._yamlBaselineRevision=null;
    this._yamlCommittedRevision=null;
  }
  canManage(){return this._hass?.user?.is_admin===true&&!this._error;}
  canEditSettings(){return this.canManage()&&Boolean(this._data)&&!this._data.configuration_managed_by_yaml;}
  residentField(scope,id,field){
    return !this._error&&Boolean(this._hass?.user?.id)&&
      this._dataActor===this._hass.user.id&&
      (this._data?.resident_controls?.[scope==="charger"?"chargers":"assets"]?.[id]||[]).includes(field);
  }
  canCharge(id,action){
    if(this.canManage())return true;
    const field=MC_CHARGE_FIELDS[action];
    return action!=="stop"&&typeof field==="string"&&this.residentField("charger",id,field);
  }
  canEditDailyAsset(id,group){
    if(this.canEditSettings())return true;
    if(!this._data||this._data.configuration_managed_by_yaml)return false;
    const fields=group==="goal"?["target_soc","requested_kwh","requested_duration_minutes","requested_budget_amount"]:
      ["ready_by","ready_by_repeat",...MC_DAYS.map(day=>"ready_day_"+day)];
    return fields.every(field=>this.residentField("asset",id,field));
  }
  canSaveDailyAsset(id,changes){
    const map={target_soc:["target_soc"],requested_kwh:["requested_kwh"],
      requested_duration_minutes:["requested_duration_minutes"],requested_budget_amount:["requested_budget_amount"],
      requested_budget_currency:["requested_budget_amount"],ready_by:["ready_by"],ready_by_local:["ready_by"],
      ready_by_repeat:["ready_by_repeat"],ready_by_weekdays:MC_DAYS.map(day=>"ready_day_"+day),
      charging_windows:MC_DAYS.map(day=>"charging_window_"+day),earliest_start_at:["earliest_start_at"],
      expected_connection_at:["expected_connection_at"]};
    return !this._data?.configuration_managed_by_yaml&&Object.keys(changes).length>0&&
      Object.keys(changes).every(key=>map[key]?.every(field=>this.residentField("asset",id,field)));
  }
  restoreViewPreferences(hass){
    // Browser-only display choices: never persist commands, goals or sources.
    const id=hass?.user?.id;
    if(!id)return;
    const key="robotix.multicharge.view.v1."+id;
    if(key===this._preferenceKey)return;
    this._preferenceKey=key;
    this._detailLevel="Basic";
    try{
      const saved=JSON.parse(globalThis.localStorage?.getItem(key)||"null");
      if(["today","tomorrow","both"].includes(saved?.day))this._day=saved.day;
      this._restoredFilter=typeof saved?.filter==="string"?saved.filter:"";
      if(MC_DEPTHS.includes(saved?.detailLevel))this._detailLevel=saved.detailLevel;
    }catch(_error){this._restoredFilter="";}
    this.applyDetailDefaults();
  }
  applyDetailDefaults(){
    this._folds["plan:options"]=this._detailLevel!=="Basic";
    this._folds["plan:technical"]=this._detailLevel==="Expert";
    this._folds["site:energy"]=this._detailLevel!=="Basic";
    this._folds["site:source-bindings"]=this._detailLevel==="Expert";
    this._folds["controller:expert"]=this._detailLevel==="Expert";
    this._settingsOpen=this._detailLevel==="Expert"?"Sources & bindings":this._detailLevel==="Advanced"?"Charging strategy":"";
  }
  setDetailLevel(level){
    if(!MC_DEPTHS.includes(level)||this.editingInProgress())return;
    this._detailLevel=level;
    // A deliberate depth switch closes expert groups, not configuration.
    for(const [scope,groups] of Object.entries(MC_OWNER_GROUPS)){
      for(const key of Object.keys(this._folds)){
        if(key.startsWith(scope+":")&&groups.some(([name])=>key.endsWith(":"+name)))delete this._folds[key];
      }
    }
    if(level==="Basic")this._open="";
    this.applyDetailDefaults();this.rememberViewPreferences();this.render();
  }
  rememberViewPreferences(){
    if(!this._preferenceKey)return;
    try{globalThis.localStorage?.setItem(this._preferenceKey,
      JSON.stringify({day:this._day,filter:this._filter,detailLevel:this._detailLevel}));}catch(_error){}
  }
  validViewFilter(filter,configuration){
    return !filter||(configuration?.chargers||[]).some(x=>filter==="charger:"+x.id)||
      (configuration?.assets||[]).some(x=>filter==="asset:"+x.id);
  }
  selectViewRange(day,filter=this._filter){
    if(!this.guardDraftNavigation())return false;
    this._day=day;this._filter=filter;this._restoredFilter=null;
    this.rememberViewPreferences();
    this._last=0;
    if(this._loading)this._refreshPending=true;else void this.load();
    return true;
  }
  watchedEntities(){
    const data=this._data||{};
    if(data===this._watchedData)return this._watchedIds;
    const cfg=data.configuration||{},refs=data.preference_entities||{};
    const ids=new Set();
    for(const row of [cfg.controller,...(cfg.assets||[]),...(cfg.chargers||[])]){
      for(const [key,value] of Object.entries(row||{}))
        if(key.endsWith("_entity")&&typeof value==="string")ids.add(value);
      const connected=row?.connected_entity;
      const attrs=this._hass?.states?.[connected]?.attributes;
      const origin=attrs?.source_entity_id;
      if(attrs?.source_type==="native_charger_status"&&typeof origin==="string"&&
          origin.startsWith("sensor.")&&origin!==connected)ids.add(origin);
    }
    for(const row of [refs.controller,...Object.values(refs.assets||{}),
                      ...Object.values(refs.chargers||{})])
      for(const value of Object.values(row||{}))
        if(typeof value==="string"&&value.includes("."))ids.add(value);
    this._watchedData=data;
    this._watchedIds=[...ids];
    return this._watchedIds;
  }
  editingInProgress(){
    // Covers first-click keyboard focus (before an input event), entered
    // drafts even after blur, and editors still open without a focused field.
    const focused=this.shadowRoot?.activeElement;
    const tab=this._tab;
    const scopedEdit=Boolean(this._editingField&&(
      ["Settings","Overview","Charging Plan","Chargeable Assets","Chargers"].includes(tab)&&this._editingField.startsWith("controller:")||
      ["Overview","Chargeable Assets","Charging Plan","Chargers"].includes(tab)&&this._editingField.startsWith("asset:")||
      tab==="Chargers"&&this._editingField.startsWith("charger:")));
    return Boolean(this._unsavedInput||scopedEdit||this._yamlEditorOpen||
      (this._manualEditor&&["Overview","Chargeable Assets","Chargers"].includes(tab))||
      (this._batteryEditor&&["Overview","Chargeable Assets","Charging Plan","Chargers"].includes(tab))||
      tab==="Overview"&&(this._assignmentEditor||this._goalEditor||this._scheduleEditor||this._assetEditor)||
      tab==="Chargeable Assets"&&(
        this._assetEditor||this._assignmentEditor||
        this._goalEditor||this._scheduleEditor||this._windowsOpen)||
      tab==="Charging Plan"&&(this._goalEditor||this._scheduleEditor)||
      tab==="Chargers"&&(this._createCharger||this._goalEditor||this._scheduleEditor)||
      focused&&focused.getAttribute?.("data-mc-view-select")==null&&
        (focused.isContentEditable||
        ["INPUT","SELECT","TEXTAREA"].includes(
          String(focused.tagName||"").toUpperCase())));
  }
  passiveRender(){
    // Never rebuild shadowRoot on external HA state changes or late plan
    // responses while a human is editing. _data remains fresh in memory.
    if(this._detached)return;
    if(this.editingInProgress()){
      for(const update of this._liveUpdates)update();
      this._manualRefresh?.();return;
    }
    this.render();
  }
  liveUpdate(update){
    // DOM-local observers, rebuilt only with their owning view. No extra
    // snapshot, scheduler or domain state. Update only existing live nodes.
    this._liveUpdates.push(update);update();
  }
  liveCharger(charger,assetId=null){
    if(!charger)return null;
    const current=this._data?.configuration?.chargers?.find(row=>row.id===charger.id);
    return current&&(assetId===null||current.asset===assetId)?current:null;
  }
  guardDraftNavigation(){
    if(!this._ownerDraftDirty)return true;
    this._ownerDraftDirty.notice.textContent=mcTr("Save or cancel your changes first");
    return false;
  }
  showEditError(container=null){
    // A rejected validation/save updates feedback *in place*: never throw
    // away the value the resident just typed to explain why it was rejected.
    const target=container||this.shadowRoot?.querySelector?.(
      ".dashboard-field-edit, .dashboard-create, .quick-goal, .assignment-editor, .dashboard-editor, .root")||
      [...(this.shadowRoot?.children||[])].find(node=>node.className==="root");
    if(!target)return;
    const existing=typeof target.querySelector==="function"?
      target.querySelector("[data-mc-edit-error]"):null;
    const message=existing||mcEl("p","message error");
    const pending=this._settingsFeedback?.status==="accepted_unconfirmed";
    message.className="message "+(pending?"pending":"error");
    message.setAttribute("role",pending?"status":"alert");
    message.setAttribute("data-mc-edit-error","");
    message.textContent=mcTr(this._settingsFeedback?.message||"Unavailable");
    if(!existing)target.append(message);
  }
  scheduleSourceRefresh(){
    if(this._detached||this._refreshTimer!==null)return;
    this._refreshTimer=setTimeout(()=>{
      this._refreshTimer=null;
      if(this._loading){this._refreshPending=true;return;}
      this._last=0;this.load();
    },this._noEntry?30000:this._error?5000:Math.max(350, 2500-(Date.now()-this._last)));
    // Does nothing in browsers; lets the source-only Node fixture exit.
    this._refreshTimer?.unref?.();
  }
  connectedCallback(){
    if(!this._detached)return;
    this._detached=false;
    this._last=0;
    if(this._loading)this._refreshPending=true;
    else if(this._hass)void this.load();
  }
  disconnectedCallback(){
    if(this._detached)return;
    this._detached=true;this._viewEpoch++;this._historyPending=null;
    if(this._refreshTimer!==null)clearTimeout(this._refreshTimer);
    this._refreshTimer=null;this._refreshPending=false;
    const root=this.shadowRoot;
    if(root?._mcAlignTimer!=null)clearTimeout(root._mcAlignTimer);
    if(root){root._mcAlignTimer=null;root._mcAlignPending=false;}
    for(const plot of root?.querySelectorAll?.(".mc-apex")||[])mcDisposeChart(plot);
  }
  setConfig(config){this._cardConfig=config||{};this.passiveRender();}
  getCardSize(){return 10;}
  set hass(value){
    const before=this._hass;
    this._hass=value;
    this.restoreViewPreferences(value);
    if(this._detached)return;
    if(this._pendingNative&&this.nativePreferenceConfirmed(this._pendingNative,value)){
      const pending=this._pendingNative;
      this._pendingNative=null;
      if(pending.editorKey&&this._editingField===pending.editorKey&&!this._unsavedInput)this._editingField="";
      this._settingsFeedback={status:"confirmed",message:"Saved"};
      this.passiveRender();
    }
    // The backend owns which meters are *only* display evidence. Their
    // high-frequency updates do not change another tab's plan or controls.
    const showDisplay=["Overview","Settings"].includes(this._tab);
    let changed=false;
    // HA can publish new context without any new state map. A single pass
    // over the selected sources is sufficient; do not allocate a change
    // array and a Set for every global HA update.
    if(before&&this._data&&before.states!==value.states){
      const displayOnly=this._data.display_only_sources||[];
      for(const id of this.watchedEntities()){
        if(before.states?.[id]===value.states?.[id])continue;
        if(!showDisplay&&displayOnly.includes(id))this._displayRefreshPending=true;
        else changed=true;
        if(changed&&(showDisplay||this._displayRefreshPending))break;
      }
    }
    if(changed||(before&&before.user?.id!==value?.user?.id))this.scheduleSourceRefresh();
    else if(!this._loading&&(!this._last||Date.now()-this._last>60000))this.load();
    else if(this._data && before?.locale?.language!==value?.locale?.language)this.passiveRender();
  }
  historyIdentity(data){
    return data?JSON.stringify([data.controller_id,data.timezone,data.start,data.end,data.configuration_revision,data.history_revision,
      Object.entries(data.active_sessions||{}).map(([uid,row])=>[uid,row.started_at,row.asset_id]).sort((a,b)=>a[0].localeCompare(b[0]))]):"";
  }
  mergeHistory(target,source){
    target.actual_slots=source.actual_slots;
    target.actual_history_quality=source.actual_history_quality;
    target.history_snapshot_at=source.history_snapshot_at||source.snapshot_at;
    target.observed_sessions=source.observed_sessions;
    const key=r=>r.charger_id+"|"+r.started_at+"|"+r.ended_at;
    const prior=new Map([...(source.completed_sessions||[]),...(source.recent_completed_sessions||[])].map(r=>[key(r),r]));
    const fields=["estimated_variable_cost","estimated_variable_cost_currency","estimated_variable_cost_quality",
      "estimated_cost","estimated_cost_currency","estimated_cost_basis","estimated_covered_cost","estimated_covered_energy_kwh","estimated_variable_cost_energy_kwh","observed_energy_kwh",
      "elapsed_minutes","average_power_kw","peak_power_kw","energy_evidence","recovered_meter","observed_portion",
      "power_coverage","observed_draw_minutes","draw_duration_quality"];
    for(const row of [...(target.completed_sessions||[]),...(target.recent_completed_sessions||[])]){
      const earlier=prior.get(key(row));
      if(earlier)for(const k of fields)if(earlier[k]!==undefined)row[k]=earlier[k];
    }
    for(const [uid,row] of Object.entries(target.active_sessions||{})){
      const earlier=source.active_sessions?.[uid];
      if(earlier?.started_at===row.started_at)
        for(const k of fields)if(earlier[k]!==undefined)row[k]=earlier[k];
    }
  }
  requestHistory(cmd,key,epoch){
    if(this._historyPending||this._detached||!this._data)return;
    const identity=this.historyIdentity(this._data);
    const actor=this._hass?.user?.id;
    const token={identity,key,epoch,actor};
    this._historyPending=token;
    const sameScope=()=>!this._detached&&this._viewEpoch===epoch&&
      this._historyPending===token&&this._hass?.user?.id===actor&&this._dataActor===actor&&
      this.historyIdentity(this._data)===identity&&this._snapshotDay+"|"+this._queryScope===key&&
      this._day+"|"+(this._tab==="Charging Plan"?this._filter:"")===key;
    const started=Date.now();
    void (async()=>{
      let changed=false;
      try{
        const history=await this._hass.callWS({...cmd,include_history:true});
        if(!sameScope()||this.historyIdentity(history)!==identity)return;
        this.mergeHistory(this._data,history);
        changed=true;
        this._historyKey=key;this._historyFetchedAt=Date.now();
        this._historyLastDuration=Date.now()-started;
      }catch(error){
        if(sameScope()){
          if(!this._data.history_snapshot_at){
            this._data.actual_history_quality="HISTORY_READ_FAILED";
            changed=true;
          }
          this._historyKey=key;this._historyFetchedAt=Date.now();
        }
      }finally{
        if(this._historyPending===token)this._historyPending=null;
        if(!this._detached){
          if(changed)this.passiveRender();
          if(this._snapshotDay+"|"+this._queryScope!==key||this.historyIdentity(this._data)!==identity||
             this._hass?.user?.id!==actor||this._day+"|"+(this._tab==="Charging Plan"?this._filter:"")!==key)this.scheduleSourceRefresh();
        }
      }
    })();
  }
  async load(){
    if(!this._hass||this._loading||this._detached)return;
    this._loading=true;this._displayRefreshPending=false;
    if(!this._data)this.passiveRender();
    const epoch=this._viewEpoch;
    const requestedDay=this._day,requestedFilter=this._filter,requestedTab=this._tab;
    // A personal plan filter must not hide other vehicles' status/history.
    const queryFilter=requestedTab==="Charging Plan"?requestedFilter:"";
    const actor=this._hass?.user?.id;
    const currentScope=()=>requestedDay===this._day&&
      queryFilter===(this._tab==="Charging Plan"?this._filter:"")&&actor===this._hass?.user?.id;
    try {
      const historyKey=requestedDay+"|"+queryFilter;
      const wantsHistory=["Overview","Charging Plan","Chargeable Assets","Chargers"].includes(this._tab);
      const beforeData=this._data,beforeActor=this._dataActor;
      const cmd={type:"robotix_multicharge/get_plan",day:requestedDay,include_history:false};
      if(queryFilter.startsWith("charger:"))cmd.charger_id=queryFilter.slice(8);
      if(queryFilter.startsWith("asset:"))cmd.asset_id=queryFilter.slice(6);
      const nextData=await this._hass.callWS(cmd);
      if(epoch!==this._viewEpoch)return;
      if(!currentScope()){
        this._refreshPending=true;return;
      }
      this._error="";this._noEntry=false;
      if(this._restoredFilter!==null){
        const restored=this._restoredFilter;
        this._restoredFilter=null;
        if(restored&&this.validViewFilter(restored,nextData.configuration)){
          this._filter=restored;this._refreshPending=true;
        }
        this.rememberViewPreferences();
      }else if(!this.validViewFilter(this._filter,nextData.configuration)){
        this._filter="";this.rememberViewPreferences();this._refreshPending=true;
      }
      if(beforeData&&beforeActor===actor&&this._historyKey===historyKey&&this.historyIdentity(beforeData)===this.historyIdentity(nextData)&&
          !["NOT_REQUESTED","HISTORY_LOADING"].includes(beforeData.actual_history_quality)&&nextData.actual_history_quality==="NOT_REQUESTED"){
        this.mergeHistory(nextData,beforeData);
      }else if(wantsHistory&&nextData.actual_history_quality==="NOT_REQUESTED"){
        this._historyFetchedAt=0;
        nextData.actual_history_quality="HISTORY_LOADING";
      }else if(wantsHistory){
        this._historyKey=historyKey;this._historyFetchedAt=Date.now();
      }
      if(this._data?.configuration_revision&&
         this._data.configuration_revision!==nextData.configuration_revision){
        // Configuration revisions invalidate authorization context, not just
        // typed values. Close the old editor instead of reusing a stale cap.
        if(this._manualEditor){this._manualDrafts={};this._manualEditor="";if(!this._ownerDraftDirty)this._unsavedInput=false;}
        // Keep unrelated owner drafts on the original revision; their Save
        // will reject instead of silently overwriting concurrent changes.
      }
      const chargerIds=new Set((nextData.configuration?.chargers||[]).map(c=>c.id));
      if(this._manualEditor&&!chargerIds.has(this._manualEditor))this._manualEditor="";
      const assetIds=new Set((nextData.configuration?.assets||[]).map(a=>a.id));
      for(const [drafts,ids] of [[this._manualDrafts,chargerIds],[this._goalDrafts,assetIds],[this._calendarDrafts,assetIds],[this._batteryDrafts,assetIds]])
        for(const id of Object.keys(drafts))if(!ids.has(id))delete drafts[id];
      this._dataActor=actor;
      this._data=nextData;
      this.reconcileNativeCommandFeedback(nextData);
      this._queryScope=queryFilter;
      this._snapshotDay=requestedDay;
      if(wantsHistory&&(nextData.actual_history_quality==="HISTORY_LOADING"||this._historyKey!==historyKey||Date.now()-this._historyFetchedAt>=30000))this.requestHistory(cmd,historyKey,epoch);
      if(this._yamlCommittedRevision&&
         this.settingsRevision()===this._yamlCommittedRevision){
        this._yamlEditorOpen=false;
        this._yamlBaselineRevision=null;
        this._yamlCommittedRevision=null;
        this._unsavedInput=false;
        this._settingsFeedback={status:"confirmed",message:this._data.saved_configuration_revision?"Saved · waiting for safe application":"Saved"};
      }
      if(this._pendingSettings&&
         this.settingsRevision()===this._pendingSettings.expected_revision){
        const pending=this._pendingSettings;
        this._settingsFeedback={status:"confirmed",message:this._data.saved_configuration_revision?"Saved · waiting for safe application":"Saved",scope:pending.scope,targetId:pending.targetId};
        this._pendingSettings=null;
        this._unsavedInput=false;
        if(pending.action==="create"&&pending.scope==="charger"){
          this._createCharger=false;this._open="charger:"+pending.targetId;
        }
        if(pending.action==="create"&&pending.scope==="asset")this._assetEditor="";
        const prefix=pending.scope+":"+pending.targetId+":";
        if(this._editingField.startsWith(prefix)&&
            (pending.fields.includes(this._editingField.slice(prefix.length))||
             this._editingField===prefix+"setup"))this._editingField="";
        if(pending.scope==="asset"){
          const id=pending.targetId,fields=pending.fields||[];
          if(fields.includes("capacity_kwh")&&fields.includes("charge_efficiency")){
            delete this._batteryDrafts[id];if(this._batteryEditor===id)this._batteryEditor="";
          }
          if(fields.includes("ready_by_repeat")){
            delete this._calendarDrafts[id];if(this._scheduleEditor===id)this._scheduleEditor="";
          }
          if(fields.includes("requested_kwh")&&fields.includes("requested_duration_minutes")){
            delete this._goalDrafts[id];if(this._goalEditor===id)this._goalEditor="";
          }
        }
      }
      if(this._pendingSettings){
        if(Date.now()-this._pendingSettings.requestedAt>15000){
          this._pendingSettings=null;
          this._settingsFeedback={status:"rejected",message:"Save not confirmed; refresh and retry"};
          if(this.editingInProgress())this.showEditError();
        }else this._refreshPending=true;
      }
      this._last=Date.now();
    }catch(error){
      if(epoch!==this._viewEpoch)return;
      if(!currentScope()){this._refreshPending=true;return;}
      this._error=error && (error.message||error.code) ? String(error.message||error.code) : "Read access unavailable";
      this._noEntry=this._error.includes("NO_CONFIG_ENTRY");
      if(this._noEntry)this._data=null;
      // A deleted selection can make a filtered query invalid. Retry the
      // unfiltered snapshot, never show data from the wrong selected range.
      if(requestedFilter&&this._error.includes("Invalid plan scope")){
        this._filter="";this.rememberViewPreferences();this._refreshPending=true;
      }
      this._last=Date.now();
      // The config entry can still be loading or temporarily reloading.
      // Reuse the one existing bounded read retry even without HA state
      // changes; never retry a physical command or touch another integration.
      this._refreshPending=true;
    }finally{
      this._loading=false;this.passiveRender();
      if(!this._detached&&this._refreshPending){
        this._refreshPending=false;this.scheduleSourceRefresh();
      }
    }
  }
  commandBusy(charger,action){
    const pending=this._commandPending[charger]||[];
    // STOP may preempt START/current/Auto on the same charger; it must
    // never wait for a different charger in the presentation layer.
    return ["stop","manual_stop"].includes(action)?
      pending.some(row=>["stop","manual_stop"].includes(row.action)):pending.length>0;
  }
  reconcileNativeCommandFeedback(data){
    for(const [charger,waiting] of Object.entries(this._commandFeedback)){
      const receipt=data?.command_outcomes?.[charger];
      const scoped=Boolean(data?.controller_id&&data?.configuration_revision)&&
        receipt?.charger_id===charger&&receipt.controller_id===data.controller_id&&
        receipt.configuration_revision===data.configuration_revision;
      if(waiting.status==="execution_unknown"){
        const recovery=data?.command_capabilities?.[charger]?.recovery_required;
        const recoveryScoped=scoped&&Boolean(receipt.request_id);
        if(recovery===true&&recoveryScoped&&!waiting.recoveryScope){
          waiting.recoveryScope={controller:receipt.controller_id,revision:receipt.configuration_revision,request:receipt.request_id};
        }else if(recovery===false&&recoveryScoped&&waiting.recoveryScope&&
                 waiting.recoveryScope.controller===receipt.controller_id&&waiting.recoveryScope.revision===receipt.configuration_revision&&
                 waiting.recoveryScope.request!==receipt.request_id&&receipt.status==="confirmed"&&["stop","pause"].includes(receipt.action)){
          // A subsequent recovery receipt supersedes the stale local alert.
          // It does not retroactively confirm the original failed request.
          delete this._commandFeedback[charger];
        }
        continue;
      }
      if(waiting.status!=="accepted_unconfirmed"||!waiting.ha_context_id)continue;
      if(scoped&&receipt.ha_context_id===waiting.ha_context_id&&
         receipt.controller_id===waiting.controller_id&&
         receipt.configuration_revision===waiting.configuration_revision&&
         ["confirmed","rejected","execution_unknown"].includes(receipt.status)){
        this._commandFeedback[charger]=receipt;
        if(receipt.status==="confirmed"){
          if(this._manualEditor===charger)this._manualEditor="";
          delete this._manualDrafts[charger];
        }
      }else if(Date.now()-waiting.requestedAt>=15000){
        // A superseded or missing receipt is not a successful physical action.
        this._commandFeedback[charger]={status:"execution_unknown",reason:"COMMAND_REQUEST_FAILED"};
      }
    }
  }
  nativeCommandEntity(charger,action){
    const field=MC_CHARGE_FIELDS[action];
    const entity=field&&this.ownerEntity("charger",charger,field);
    return typeof entity==="string"&&entity.startsWith("button.")?entity:null;
  }
  async command(charger,action,manualRequest=null){
    if(this.commandBusy(charger,action)||!this._hass||!this.canCharge(charger,action))return;
    // Ordinary controls use the exact native owning Charger device.
    // A structured one-off request remains a single authorized transaction.
    const native=manualRequest===null&&["manual_start","manual_stop","auto","stop","pause","resume"].includes(action);
    const structured=manualRequest!==null&&["manual_start","manual_adjust"].includes(action);
    const entity=this.nativeCommandEntity(charger,action);
    const revision=this._data?.configuration_revision;
    const controller=this._data?.controller_id;
    if(!entity||(!native&&!structured)||(native&&typeof this._hass.callService!=="function")||
       (structured&&(!revision||typeof this._hass.callWS!=="function"))){
      this._commandFeedback[charger]={status:"rejected",reason:"SOURCE_NOT_SELECTED"};
      this.passiveRender();return;
    }
    const token={action};
    const pending=this._commandPending[charger]||(this._commandPending[charger]=[]);
    pending.push(token);this._latestCommand[charger]=token;
    this._commandFeedback[charger]={status:"requested",reason:"Pending"};
    const submittedManualEditor=this._manualEditor===charger&&["manual_start","manual_adjust","manual_stop","auto"].includes(action);
    this.passiveRender();
    try {
      let outcome;
      if(native){
        // A native HA service acknowledgement is not itself physical proof.
        // Match the exact HA context against the existing owner receipt.
        const response=await this._hass.callService("button","press",{entity_id:entity});
        const ha_context_id=response?.context?.id;
        outcome=typeof ha_context_id==="string"&&ha_context_id?
          {status:"accepted_unconfirmed",reason:"Pending",ha_context_id,
            controller_id:controller,configuration_revision:revision,requestedAt:Date.now()}:
          {status:"execution_unknown",reason:"COMMAND_REQUEST_FAILED"};
      }else{
        // HA's native response-bearing entity action retains the full atomic
        // one-off intent and exact session identity, without a custom WS route.
        const service_data={...manualRequest,action,expected_revision:revision};
        const epoch=this._data?.command_request_epoch;
        if(typeof crypto!=="undefined"&&typeof crypto.randomUUID==="function")
          service_data.request_id=epoch?"mc1:"+epoch+":"+crypto.randomUUID():crypto.randomUUID();
        const reply=await this._hass.callWS({type:"call_service",domain:"robotix_multicharge",
          service:"charging_action",target:{entity_id:entity},service_data,return_response:true});
        const receipt=reply?.response;
        outcome=receipt&&reply?.context?.id&&receipt.ha_context_id===reply.context.id&&
          receipt.charger_id===charger&&receipt.controller_id===controller&&
          (receipt.configuration_revision===revision||(receipt.status==="rejected"&&receipt.reason==="STALE_SETTINGS_REFRESH"))&&
          ["confirmed","rejected","execution_unknown"].includes(receipt.status)?
          receipt:{status:"execution_unknown",reason:"COMMAND_REQUEST_FAILED"};
      }
      // A late response from the preempted action cannot overwrite STOP.
      if(this._latestCommand[charger]===token){
        this._commandFeedback[charger]=outcome;
        if(outcome.status==="confirmed"&&["manual_start","manual_stop","manual_adjust","auto"].includes(action)){
          if(this._manualEditor===charger)this._manualEditor="";
          delete this._manualDrafts[charger];
        }
      }
      if(native)this.reconcileNativeCommandFeedback(this._data);
      await this.refreshCommandEvidence();
    }catch(error){
      const retryBoundary=/REQUEST_EPOCH_EXPIRED|REQUEST_RETRY_CAPACITY/.test(String(error?.message||error));
      if(this._latestCommand[charger]===token)this._commandFeedback[charger]={
        status:retryBoundary?"rejected":"execution_unknown",reason:retryBoundary?"Settings changed; refresh and retry":"COMMAND_REQUEST_FAILED"
      };
      // Refresh evidence only. Never automatically dispatch a new identity.
      await this.refreshCommandEvidence();
    }finally{
      const index=pending.indexOf(token);if(index>=0)pending.splice(index,1);
      if(!pending.length){delete this._commandPending[charger];delete this._latestCommand[charger];}
      if(submittedManualEditor&&!this._manualEditor&&!this._ownerDraftDirty)this.render();
      else this.passiveRender();
    }
  }
  async refreshCommandEvidence(){
    this._last=0;
    if(this._loading)this._refreshPending=true;
    else await this.load();
  }
  settingsRevision(){return this._data?.saved_configuration_revision||this._data?.configuration_revision;}
  savedConfig(){return this._data?.saved_configuration||this._data?.configuration;}
  async saveSettings(scope,targetId,changes,action,structural=false,expectedRevision=this.settingsRevision(),errorTarget=null){
    if(this._settingsBusy||this._pendingSettings||!this._hass||!this._data||
       !(this.canEditSettings()||scope==="asset"&&(action||"save")==="save"&&!structural&&this.canSaveDailyAsset(targetId,changes)))return;
    const preserveDraft=this.editingInProgress();
    if(expectedRevision!==this.settingsRevision()){
      this._settingsFeedback={status:"rejected",message:"Settings changed; refresh and retry"};
      this.showEditError(errorTarget);return false;
    }
    if(!expectedRevision){
      this._settingsFeedback={status:"rejected",message:"Unavailable"};
      if(preserveDraft)this.showEditError();else this.render();
      return;
    }
    this._settingsBusy=true;
    this._settingsFeedback={status:"requested",message:"Pending"};
    if(!preserveDraft)this.render();
    let admitted=false;
    try{
      const transportChanges={...changes};
      if(scope==="asset")for(const field of MC_EDIT_DATES){
        const value=transportChanges[field];
        if(typeof value==="string"&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?$/.test(value)){
          delete transportChanges[field];transportChanges[field+"_local"]=value;
        }
      }
      const receipt=await this._hass.callWS({
        type:"robotix_multicharge/update_settings",
        scope,target_id:targetId,changes:transportChanges,action:action||"save",
        structural,
        expected_revision:expectedRevision
      });
      if(receipt.status!=="accepted_unconfirmed"||!receipt.expected_revision)
        throw new Error("Settings change was not admitted");
      this._pendingSettings={expected_revision:receipt.expected_revision,scope,targetId,action:action||"save",fields:Object.keys(changes),requestedAt:Date.now()};
      this._settingsFeedback={status:"accepted_unconfirmed",message:"Pending"};
      this._last=0;
      admitted=true;
      return true;
    }catch(error){
      const detail=[error?.message,error?.code].filter(Boolean).join(" ");
      const reason=detail.includes("CHARGER_BUSY_STOP_FIRST")?
        (Object.hasOwn(changes,"control_owner")?"Stop charging with the current owner before changing activation":"Stop charging before changing charger"):
        detail.includes("CHARGER_HAS_OTHER_ASSET")?
          "Unassign the other vehicle first":
        (detail.includes("STALE_SETTINGS_REFRESH")||detail.includes("stale_settings"))?
          "Settings changed; refresh and retry":
        detail.includes("STRUCTURAL_SAVE_REQUIRES_IDLE")?
          "Stop all managed chargers and verify idle power before changing electrical wiring or sources":
        detail.includes("SETTINGS_CONTROL_RECONCILIATION_REQUIRED")?
          "Reconcile outstanding charging commands before changing configuration":
        detail.includes("SETTINGS_PERSISTENCE_UNAVAILABLE")?
          "Settings could not be persisted; existing configuration retained":
        detail.includes("CHARGER_POWER_ENVELOPE_INVALID")?
          "Minimum and maximum power must fit the declared charger capacity":
        detail.includes("CHARGER_POWER_STEP_INVALID")?
          "No supported current step fits the configured power range":
        detail.includes("CHARGER_VOLTAGE_INVALID")?
          "Check the declared voltage per phase":
        detail.includes("CHARGER_PHASE_COUNT_INVALID")||detail.includes("CHARGER_PHASE_MAPPING_INVALID")?
          "Check phase count and phase mapping":
        detail.includes("DEDICATED_ASSIGNMENT_INVALID")?
          "Fixed assignment requires a permanent selected vehicle and connection source":
        detail.includes("SETTINGS_REJECTED")?
          "Settings rejected; check source, value and physical idle status":
          "Settings unavailable; check permissions, sources and connection";
      this._settingsFeedback={status:"rejected",message:reason};
      return false;
    }finally{
      this._settingsBusy=false;
      if(this._pendingSettings){if(this._loading)this._refreshPending=true;else await this.load();}
      if(preserveDraft&&(!admitted||this._pendingSettings))this.showEditError(errorTarget);
      else this.render();
    }
  }
  dashboardFieldControl(container,scope,record,field){
    // The UI is a typed projection of the established backend schema, never
    // a JSON document, separate settings store or native HA Options detour.
    // Optional Asset policy fields use the authoritative effective defaults
    // already published by the runtime; opening a form never persists them.
    const prior=record[field]??(field==="resident_access"?"admin_only":scope==="asset"?this._data?.asset_policy_defaults?.[field]:undefined);
    if(field==="phase_limits_a"||field==="ready_by_weekdays"||
       field==="charging_windows"){
      const inputs={};
      const keys=field==="phase_limits_a"?["L1","L2","L3"]:MC_DAYS;
      for(const key of keys){
        const value=(prior||{})[key];
        if(field==="charging_windows"){
          const line=mcEl("div","dashboard-schedule-day");
          const enabled=this.field(line,key,value?"yes":"no",null,[
            ["no","Off"],["yes","On"]]);
          const start=this.field(line,"Start",value?.start||"22:00","time");
          const end=this.field(line,"End",value?.end||"06:00","time");
          inputs[key]={enabled,start,end};
          container.append(line);
        }else{
          const unit=field==="phase_limits_a"?" A":"";
          inputs[key]=this.field(container,key+unit,value??"",
            field==="phase_limits_a"?"number":"time");
        }
      }
      return ()=>{
        const result={};
        for(const key of keys){
          if(field==="charging_windows"){
            if(inputs[key].enabled.value==="yes"){
              const a=inputs[key].start.value,b=inputs[key].end.value;
              if(!a||!b||a===b)throw Error("Charging window requires different times");
              result[key]={start:a,end:b};
            }
          }else{
            const value=inputs[key].value;
            if(value!==""){
              const num=Number(value);
              if(field==="phase_limits_a"&&!Number.isFinite(num))
                throw Error("Invalid phase current");
              result[key]=field==="phase_limits_a"?num:value;
            }
          }
        }
        return Object.keys(result).length?result:null;
      };
    }
    if(field==="phase_ids"){
      const checked={};
      for(const key of ["L1","L2","L3"]){
        const input=mcEl("input");input.setAttribute("type","checkbox");
        input.checked=(prior||[]).includes(key);
        const label=mcEl("label","dashboard-check",key);
        label.append(input);container.append(label);checked[key]=input;
      }
      return ()=>{
        const values=Object.keys(checked).filter(key=>checked[key].checked);
        return values.length?values:null;
      };
    }
    if(field==="connected_states"||field==="disconnected_states"){
      const list=mcEl("div"),entries=[];
      const add=value=>{
        const row=mcEl("div","row"),input=this.field(row,"Native status",value,"text");
        const entry={input,removed:false};
        row.append(mcButton("Remove",()=>{entry.removed=true;row.hidden=true;input.value="";input.dispatchEvent?.(new Event("change",{bubbles:true}));}));
        entries.push(entry);list.append(row);
      };
      for(const value of Array.isArray(prior)?prior:[])add(value);
      container.append(list,mcButton("Add",()=>add("")));
      return ()=>{
        const values=entries.filter(entry=>!entry.removed).map(entry=>entry.input.value.trim()).filter(Boolean);
        return values.length?values:null;
      };
    }
    if(MC_EDIT_DATES.has(field)){
      const zone=this._data?.timezone||"UTC";
      const local=value=>{
        if(!value||!Number.isFinite(Date.parse(value)))return "";
        const p=Object.fromEntries(new Intl.DateTimeFormat("en-CA",{timeZone:zone,year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",second:"2-digit",hourCycle:"h23"}).formatToParts(new Date(value)).map(p=>[p.type,p.value]));
        return p.year+"-"+p.month+"-"+p.day+"T"+p.hour+":"+p.minute+":"+p.second;
      };
      const initial=local(prior),input=this.field(container,mcTr(MC_OWNER_NAMES[field])+" ("+zone+")",initial,"datetime-local");
      input.setAttribute("step","1");
      // Browsers normalize zero seconds away. Compare the normalized form
      // and retain the original absolute timestamp, including its DST fold.
      const unchanged=input.value;
      const read=()=>input.value===unchanged?(prior??null):input.value||null;
      read.setValue=value=>{input.value=local(value);};return read;
    }
    if(MC_EDIT_SOURCE_DOMAINS[field]){
      const domains=MC_EDIT_SOURCE_DOMAINS[field],states=this._hass?.states||{};
      const sources=Object.keys(states).filter(name=>domains.includes(name.split(".")[0])).sort();
      const pairs=[["",mcTr("Not configured")],...sources.map(name=>[name,(states[name]?.attributes?.friendly_name?states[name].attributes.friendly_name+" · ":"")+name])];
      if(prior&&!sources.includes(prior))pairs.push([prior,prior+" · "+mcTr("Unavailable")]);
      const choice=this.field(container,MC_OWNER_NAMES[field]||field,prior??"",null,pairs);
      const reference=mcEl("div","owner-field-value");
      const updateReference=()=>reference.replaceChildren(...(choice.value?[mcEntityReference(choice.value)]:[]));
      let afterChange;
      choice.addEventListener("change",()=>{updateReference();afterChange?.();});
      container.append(reference);updateReference();
      const read=()=>choice.value||null;
      read.onChange=callback=>{afterChange=callback;};
      read.setValue=value=>{
        if(value&&!pairs.some(pair=>pair[0]===value)&&domains.includes(String(value).split(".")[0])){
          const opt=mcEl("option","",value+" · "+mcTr("Unavailable"));opt.value=value;choice.append(opt);pairs.push([value,value]);
        }
        choice.value=value??"";updateReference();
      };
      return read;
    }
    let options=null;
    if(field==="kind")options=scope==="charger"?
      ["on_off","variable_current"]:
      ["car","bicycle","motorcycle","scooter","other"];
    else if(field==="asset")options=["",...(this._data?.configuration?.assets||[]).map(x=>x.id)];
    else if(field==="dedicated_asset_id")options=["",...(record.asset?[record.asset]:[])];
    else if(field==="plan_color")options=Object.keys(this._data?.plan_palette||{});
    else options=MC_EDIT_ENUM[field]||null;
    if(MC_EDIT_BOOLEAN.has(field))options=prior===undefined?["","true","false"]:["true","false"];
    if(options){
      const captions={resident_access:{admin_only:"Administrators only",ha_permissions:"Allowed by Home Assistant permissions"},plan_label_mode:{vehicle:"Vehicle",charger:"Charger",both:"Vehicle + Charger"},plan_color_by:{vehicle:"Vehicle",charger:"Charger"},show_indicative_forecast:{true:"Show (not reserved)",false:"Hide"},solar_source_kind:{none:"Not configured",intervals:"Qualified Solar intervals",grid_export:"Measured grid export",direct_surplus:"Measured solar surplus"},grid_power_direction:{import_positive:"Import is positive",export_positive:"Export is positive"}};
      const pairs=options.map(key=>[key,field==="control_owner"?(key==="multicharge"?mcTr("Active"):mcTr("Inactive")):
        MC_EDIT_BOOLEAN.has(field)&&field!=="show_indicative_forecast"?mcTr(key==="true"?"Yes":key==="false"?"No":"Not configured"):
        field==="asset"||field==="dedicated_asset_id"?((this._data?.configuration?.assets||[]).find(row=>row.id===key)?.name||key||mcTr("No vehicle")):
        mcTr(captions[field]?.[key]||key||"Not configured")]);
      if(prior!==undefined&&!pairs.some(x=>x[0]===String(prior)))
        pairs.unshift([String(prior),String(prior)]);
      const choice=this.field(container,MC_OWNER_NAMES[field]||field,
        prior===undefined?"":String(prior),null,pairs);
      const read=()=>MC_EDIT_BOOLEAN.has(field)?
        (choice.value===""?null:choice.value==="true"):MC_EDIT_NUMBERS.has(field)?
        (choice.value===""?null:Number(choice.value)):choice.value||null;
      read.setValue=value=>{choice.value=String(value??"");};return read;
    }
    const type=MC_EDIT_NUMBERS.has(field)?"number":"text";
    const fieldInput=this.field(container,MC_OWNER_NAMES[field]||field,
      prior===undefined||prior===null?"":prior,type);
    if(type==="number"){
      const native=this._hass?.states?.[this.ownerEntity(scope,record.id,field)]?.attributes||{};
      const integerFields=new Set(["max_parallel","power_adjustment_interval_minutes","requested_duration_minutes","priority","phase_count"]);
      fieldInput.setAttribute("step",String(native.step??(integerFields.has(field)?1:"any")));
      for(const bound of ["min","max"])if(native[bound]!=null&&Number.isFinite(Number(native[bound])))fieldInput.setAttribute(bound,String(native[bound]));
      fieldInput.setAttribute("inputmode","decimal");
    }
    if(/currency$/.test(field)){
      fieldInput.setAttribute("maxlength","3");fieldInput.setAttribute("pattern","[A-Za-z]{3}");
    }
    const read=()=>{
      const value=fieldInput.value.trim();
      if(!value)return null;
      if(MC_EDIT_NUMBERS.has(field)){
        const numeric=Number(value);
        if(!Number.isFinite(numeric))throw Error("Invalid number");
        return numeric;
      }
      return /currency$/.test(field)?value.toUpperCase():value;
    };
    read.setValue=value=>{fieldInput.value=String(value??"");};return read;
  }
  contextualField(container,scope,record,field,label,unit="",origin=""){
    const key=scope+":"+record.id+":"+field;
    const open=this._editingField===key&&(this._editingOrigin||"")===origin;
    const row=mcEl("div","owner-field"),info=mcEl("div","owner-field-info");
    info.append(mcEl("div","owner-field-label",mcTr(label)),MC_EDIT_SOURCE_DOMAINS[field]&&record[field]?mcEntityReference(record[field]):mcEl("div","owner-field-value",unit&&record[field]!=null?String(record[field])+" "+unit:mcOwnerReadValue(record[field],field,this._data?.timezone)));
    row.append(info);
    if(this.canEditSettings()){
      const edit=mcButton(mcTr("Edit"),()=>{
        if(this._unsavedInput||this._settingsBusy||this._pendingSettings)return;
        this._goalEditor="";this._scheduleEditor="";this._batteryEditor="";
        this._editingField=open?"":key;this._editingOrigin=open?"":origin;this.render();
      });
      edit.setAttribute("aria-label",mcTr("Edit")+" "+mcTr(label));row.append(edit);
    }
    container.append(row);
    if(this.canEditSettings()&&open)this.dashboardEditField(container,scope,record,field,unit,label);
  }
  dashboardEditField(container,scope,record,field,unit="",label=""){
    const body=mcEl("div","dashboard-field-edit");
    body.setAttribute("data-edit-field",scope+":"+record.id+":"+field);
    const revision=this.settingsRevision();
    if(unit)body.append(mcEl("p","muted small",mcTr(label||MC_OWNER_NAMES[field]||field)+" ("+unit+")"));
    let read=this.dashboardFieldControl(body,scope,record,field);
    const actions=mcEl("div","dashboard-edit-actions");
    const submit=mcButton(mcTr("Save"),async()=>{
      if(!revision||revision!==this.settingsRevision()){
        this._settingsFeedback={status:"rejected",message:"Settings changed; refresh and retry"};
        this.showEditError(body);return;
      }
      let value;
      try{value=read();}catch(e){
        this._settingsFeedback={status:"rejected",message:String(e.message)};
        this.showEditError(body);return;
      }
      const ok=await this.saveSettings(scope,record.id,{[field]:value},"save",true,revision,body);
      if(ok&&this._settingsFeedback?.status==="confirmed"){this._editingField="";this._editingOrigin="";this.render();}
    });
    submit.disabled=this._settingsBusy||Boolean(this._pendingSettings);
    actions.append(submit,mcButton(mcTr("Cancel"),()=>{
      this._editingField="";this._editingOrigin="";this.render();
    }));
    const notice=mcEl("p","muted small");
    notice.setAttribute("role","status");
    let initial;
    try{initial=JSON.stringify(read());}catch(_error){initial=undefined;}
    const changed=()=>{
      let dirty=true;
      try{dirty=JSON.stringify(read())!==initial;}catch(_error){}
      this._unsavedInput=dirty;
      this._ownerDraftDirty=dirty?{wrapper:body,notice,revision}:null;
      if(!dirty)notice.textContent="";
    };
    const bind=node=>{if(["INPUT","SELECT","TEXTAREA"].includes(node.tagName)){node.addEventListener("input",changed);node.addEventListener("change",changed);}for(const child of node.children||[])bind(child);};
    bind(body);body.append(notice,actions);container.append(body);
  }
  dashboardDelete(container,scope,record){
    if(!this.canEditSettings()||scope==="controller")return;
    const key=scope+":"+record.id;
    const box=mcEl("div","dashboard-danger");
    if(this._confirmDelete===key){
      const revision=this.settingsRevision();
      box.append(mcEl("span","muted small",
        mcTr("Confirm removal")+" · "+record.name+
        " · "+mcTr("Native history is retained")));
      box.append(mcButton(mcTr("Confirm removal"),async()=>{
        if(!this.guardDraftNavigation())return;
        const ok=await this.saveSettings(scope,record.id,{},"delete",true,revision,box);
        if(ok){this._confirmDelete="";this._open="";this.render();}
      }));
      box.append(mcButton(mcTr("Cancel"),()=>{
        this._confirmDelete="";this.render();
      }));
    }else box.append(mcButton(mcTr("Remove")+" "+record.name,()=>{
      if(!this.guardDraftNavigation())return;
      this._confirmDelete=key;this.render();
    }));
    container.append(box);
  }
  ownerEntity(scope,uid,field){
    const prefs=this._data?.preference_entities||{};
    const group=scope==="controller"?prefs.controller:
      scope==="asset"?prefs.assets?.[uid]:prefs.chargers?.[uid];
    return group?.[field]||null;
  }
  nativePreferenceConfirmed(pending,hass=this._hass){
    const state=hass?.states?.[pending.entity];
    if(!state||state.state!==pending.expected)return false;
    if(!Object.hasOwn(pending,"assetId"))return true;
    const ids=state.attributes?.asset_ids_by_option;
    return Boolean(ids&&Object.hasOwn(ids,state.state)&&ids[state.state]===pending.assetId);
  }
  async nativeSelect(scope,uid,field,option,errorTarget=null){
    const entity=this.ownerEntity(scope,uid,field);
    if(!this.canEditSettings()||!entity||!this._hass?.callService){
      this._settingsFeedback={status:"rejected",message:"Unavailable"};
      this.render();return;
    }
    const preserveDraft=this._unsavedInput;
    this._settingsBusy=true;
    this._settingsFeedback={status:"requested",message:"Updating"};
    if(!preserveDraft)this.render();
    try{
      const expected=field==="mode"?MC_MODE_SELECT[option]||option:option;
      const isAssignment=scope==="charger"&&field==="asset";
      const pending={entity,expected,editorKey:isAssignment?"charger:"+uid+":asset":null};
      if(isAssignment){
        const nativeIds=this._hass?.states?.[entity]?.attributes?.asset_ids_by_option;
        const ids=this._data?.asset_selection_options||nativeIds;
        if(!ids||!Object.hasOwn(ids,expected)||
           (nativeIds&&(!Object.hasOwn(nativeIds,expected)||nativeIds[expected]!==ids[expected])))
          throw Error("Settings changed; refresh and retry");
        pending.assetId=ids[expected];
      }
      await this._hass.callService("select","select_option",{
        entity_id:entity,option:expected
      });
      this._pendingNative=pending;
      this._last=0;
      await this.load();
      if(this.nativePreferenceConfirmed(pending)){
        this._pendingNative=null;
        this._settingsFeedback={status:"confirmed",message:"Saved"};
      }else{
        this._settingsFeedback={status:"accepted_unconfirmed",message:"Updating"};
      }
    }catch(error){
      this._settingsFeedback={status:"rejected",message:String(error?.message||"Selection rejected").slice(0,210)};
    }finally{this._settingsBusy=false;if(preserveDraft&&this._settingsFeedback?.status==="rejected")this.showEditError(errorTarget);else this.render();}
  }
  async nativeText(scope,uid,field,value){
    const entity=this.ownerEntity(scope,uid,field);
    if(!(this.canEditSettings()||scope==="asset"&&field.startsWith("charging_window_")&&this.residentField(scope,uid,field))||!entity||!this._hass?.callService||this._settingsBusy)
      return;
    const preserveDraft=this._unsavedInput;
    this._settingsBusy=true;
    this._settingsFeedback={status:"requested",message:"Updating"};
    try{
      await this._hass.callService("text","set_value",{entity_id:entity,value});
      this._pendingNative={entity,expected:value};
      this._last=0;await this.load();
      const observed=this._hass?.states?.[entity]?.state;
      const confirmed=observed===value;
      if(confirmed)this._pendingNative=null;
      this._settingsFeedback={
        status:confirmed?"confirmed":"accepted_unconfirmed",
        message:confirmed?"Saved":"Awaiting native state"
      };
    }catch(error){
      this._settingsFeedback={status:"rejected",
        message:String(error?.message||"Window settings rejected")};
    }finally{this._settingsBusy=false;if(preserveDraft&&this._settingsFeedback?.status==="rejected")this.showEditError();else this.render();}
  }
  async nativeButton(scope,uid,field){
    const entity=this.ownerEntity(scope,uid,field);
    if(!this.canManage()||!entity||!this._hass?.callService){
      this._settingsFeedback={status:"rejected",message:"Unavailable"};
      this.render();return;
    }
    this._settingsBusy=true;
    this._settingsFeedback={status:"requested",message:"Pending"};
    this.render();
    try{
      await this._hass.callService("button","press",{entity_id:entity});
      this._last=0;
      await this.load();
      this._settingsFeedback={status:"confirmed",message:"Confirmed"};
    }catch(error){
      this._settingsFeedback={status:"rejected",message:"Unavailable"};
    }finally{this._settingsBusy=false;this.render();}
  }
  async nativeNumber(scope,uid,field,value,errorTarget=null){
    const entity=this.ownerEntity(scope,uid,field);
    if(!this.canEditSettings()||this._settingsBusy||!entity||
       typeof this._hass?.callService!=="function"||!Number.isFinite(value)){
      this._settingsFeedback={status:"rejected",message:"Unsupported number value"};
      this.showEditError(errorTarget);return;
    }
    this._settingsBusy=true;
    this._settingsFeedback={status:"requested",message:"Applying"};
    const preserveDraft=this._unsavedInput;
    if(!preserveDraft)this.render();
    try{
      await this._hass.callService("number","set_value",{
        entity_id:entity,value
      });
      this._last=0;
      await this.load();
      const state=this._hass?.states?.[entity]?.state;
      const confirmed=state!==undefined&&state!=="unknown"&&
        state!=="unavailable"&&Math.abs(Number(state)-value)<0.00001;
      // A Charger may quantize a requested kW into real physical Amp steps:
      // never claim a requested setpoint equals physically measured power.
      this._settingsFeedback={
        status:confirmed?"confirmed":"accepted_unconfirmed",
        message:confirmed?"Saved":"Awaiting native Charger readback"
      };
      if(!confirmed&&field!=="set_charging_power_kw")
        this._pendingNative={entity,expected:String(value)};
    }catch(error){
      this._settingsFeedback={status:"rejected",message:String(
        error?.message||"Number rejected by Home Assistant"
      )};
    }finally{
      this._settingsBusy=false;
      if(preserveDraft&&this._settingsFeedback?.status==="rejected")this.showEditError(errorTarget);
      else this.render();
    }
  }
  nativeNumberEditor(container,scope,uid,field,label,fallback,unit=""){
    const entity=this.ownerEntity(scope,uid,field);
    if(!this.canEditSettings()||!entity)return;
    const native=this._hass?.states?.[entity];
    const state=native?.state;
    const observed=state!==undefined&&state!=="unavailable"&&
      state!=="unknown"&&state!==""&&Number.isFinite(Number(state))?
      Number(state):fallback;
    const row=mcEl("div","field native-number");
    const labelNode=mcEl("label","",mcTr(label)+(unit?" ("+unit+")":""));
    const control=mcEl("div","row");
    const input=mcEl("input");
    input.setAttribute("type","number");
    input.setAttribute("aria-label",mcTr(label));
    const controlId="multicharge-native-number-"+(this._fieldSequence++);
    input.setAttribute("id",controlId);
    labelNode.setAttribute("for",controlId);
    input.value=observed===undefined||observed===null?"":String(observed);
    const attr=native?.attributes||{};
    if(Number.isFinite(Number(attr.min))&&attr.min!==undefined)
      input.setAttribute("min",String(attr.min));
    if(Number.isFinite(Number(attr.max))&&attr.max!==undefined)
      input.setAttribute("max",String(attr.max));
    input.setAttribute("step",String(attr.step||0.01));
    input.disabled=this._settingsBusy||native?.state==="unavailable";
    control.append(input);row.append(labelNode,control);
    const sessionStart=this._data?.active_sessions?.[uid]?.started_at;
    this.stageNativeEdit(row,[input],async()=>{
      const value=Number(input.value);
      if(!input.value.trim()||!Number.isFinite(value)||
         (attr.min!=null&&value<Number(attr.min))||(attr.max!=null&&value>Number(attr.max))){
        this._settingsFeedback={status:"rejected",message:"Number outside allowed range"};
        this.showEditError(row);return;
      }
      if(field==="set_charging_power_kw"&&sessionStart!==this._data?.active_sessions?.[uid]?.started_at){
        this._settingsFeedback={status:"rejected",message:"Charging session changed; refresh and retry"};
        this.showEditError(row);return;
      }
      await this.nativeNumber(scope,uid,field,value,row);
    },!input.disabled);
    container.append(row);
  }
  nativeRepeatEditor(container,asset){
    if(!this.canEditDailyAsset(asset.id,"schedule"))return;
    const zone=this._data?.timezone||"UTC";
    const parts=instant=>Object.fromEntries(new Intl.DateTimeFormat("en-CA",{
      timeZone:zone,year:"numeric",month:"2-digit",day:"2-digit",
      hour:"2-digit",minute:"2-digit",hourCycle:"h23"
    }).formatToParts(instant).map(p=>[p.type,p.value]));
    const today=parts(new Date());
    const anchor=asset.ready_by?parts(new Date(asset.ready_by)):null;
    const savedDays={...(asset.ready_by_weekdays||{})};
    if(asset.ready_by_repeat==="weekly"&&anchor&&!Object.keys(savedDays).length){
      const day=new Intl.DateTimeFormat("en-US",{timeZone:zone,weekday:"short"}).format(new Date(asset.ready_by)).toLowerCase();
      savedDays[day]=anchor.hour+":"+anchor.minute;
    }
    const savedTimes=Object.values(savedDays);
    const draft=this._calendarDrafts[asset.id]||{
      mode:asset.ready_by_repeat==="weekly"?"specific_days":asset.ready_by_repeat==="daily"?"daily":
        asset.ready_by_repeat==="specific_days"?"specific_days":asset.ready_by?"once":"none",
      date:anchor?anchor.year+"-"+anchor.month+"-"+anchor.day:today.year+"-"+today.month+"-"+today.day,
      clock:anchor?anchor.hour+":"+anchor.minute:savedTimes[0]||"",
      days:savedDays,overrides:new Set(savedTimes).size>1,revision:this.settingsRevision()
    };
    const remember=()=>{this._calendarDrafts[asset.id]=draft;this._unsavedInput=true;};
    container.append(mcEl("h4","specific-day-calendar",mcTr("Charging days")));
    const choices=mcEl("div","chips schedule-modes");
    choices.setAttribute("aria-label",mcTr("Charging schedule"));
    for(const [mode,label] of [["once","Once"],["daily","Daily"],["specific_days","Specific days"],["none","No deadline"]]){
      const button=mcButton(mcTr(label),()=>{
        if(mode==="specific_days"&&draft.mode==="daily"&&!Object.keys(draft.days).length){
          for(const day of Object.keys(MC_DAY_NAMES))draft.days[day]=draft.clock;
        }
        draft.mode=mode;remember();this.render();
      },draft.mode===mode?"active":"");
      button.setAttribute("aria-pressed",String(draft.mode===mode));choices.append(button);
    }
    container.append(choices);
    if(draft.mode!=="none"){
      if(draft.mode==="specific_days"){
        const days=mcEl("div","chips schedule-days");
        for(const [day,label] of Object.entries(MC_DAY_NAMES)){
          const selected=Object.prototype.hasOwnProperty.call(draft.days,day);
          const button=mcButton(mcTr(label).slice(0,3),()=>{
            if(selected)delete draft.days[day];else draft.days[day]=draft.clock;
            remember();this.render();
          },selected?"active":"");
          button.setAttribute("aria-label",mcTr(label));button.setAttribute("aria-pressed",String(selected));days.append(button);
        }
        container.append(days);
      }
      const line=mcEl("div","goal-controls schedule-time");
      if(draft.mode==="once"){
        const date=this.field(line,mcTr("Date"),draft.date,"date");
        date.addEventListener("input",()=>{draft.date=date.value;remember();});
        date.addEventListener("change",()=>{draft.date=date.value;remember();});
      }
      const clock=this.field(line,mcTr("Ready By"),draft.clock,"time");
      const changeClock=()=>{
        const previous=draft.clock;draft.clock=clock.value;
        if(draft.mode==="specific_days"){
          for(const day of Object.keys(draft.days)){
            if(!draft.overrides||draft.days[day]===previous||!draft.days[day])draft.days[day]=clock.value;
          }
        }
        remember();
      };
      clock.addEventListener("input",changeClock);clock.addEventListener("change",()=>{changeClock();this.render();});
      container.append(line);
      if(draft.mode==="specific_days"){
        const toggle=mcButton(mcTr(draft.overrides?"Hide different times":"Different times per day"),()=>{
          draft.overrides=!draft.overrides;remember();this.render();
        });
        toggle.setAttribute("aria-expanded",String(draft.overrides));container.append(toggle);
        if(draft.overrides){
          const overrides=mcEl("div","goal-controls");
          for(const [day,label] of Object.entries(MC_DAY_NAMES)){
            if(!Object.prototype.hasOwnProperty.call(draft.days,day))continue;
            const time=this.field(overrides,mcTr(label),draft.days[day],"time");
            const update=()=>{draft.days[day]=time.value;remember();};
            time.addEventListener("input",update);time.addEventListener("change",update);
          }
          container.append(overrides);
        }
      }
    }
    const actions=mcEl("div","controls schedule-actions");
    const save=mcButton(mcTr("Save schedule"),async()=>{
      remember();
      let changes={ready_by_repeat:"none",ready_by:null,ready_by_weekdays:null};
      const validClock=value=>/^([01]\d|2[0-3]):[0-5]\d$/.test(value);
      const reject=message=>{this._settingsFeedback={status:"rejected",message};this.showEditError(container);};
      if(draft.mode==="specific_days"){
        if(!Object.keys(draft.days).length)return reject("Select at least one day");
        if(!Object.values(draft.days).every(validClock))return reject("Set Ready By time for selected days");
        changes.ready_by_repeat="specific_days";changes.ready_by_weekdays={...draft.days};
      }else if(draft.mode==="once"||draft.mode==="daily"){
        if(!validClock(draft.clock)||!draft.date)return reject("Set Ready By time");
        const localToday=today.year+"-"+today.month+"-"+today.day;
        if(draft.mode==="once"&&draft.date+"T"+draft.clock<=localToday+"T"+today.hour+":"+today.minute)
          return reject("Choose a future date and time");
        delete changes.ready_by;
        changes.ready_by_repeat=draft.mode==="daily"?"daily":"none";
        changes.ready_by_local=(draft.mode==="daily"?localToday:draft.date)+"T"+draft.clock+":00";
      }
      const accepted=await this.saveSettings("asset",asset.id,changes,"save",false,draft.revision,container);
      if(accepted&&this._settingsFeedback?.status==="confirmed"){
        delete this._calendarDrafts[asset.id];this._scheduleEditor="";this.render();
      }
    });
    save.disabled=this._settingsBusy;
    save.className="active";
    actions.append(mcButton(mcTr("Cancel"),()=>{delete this._calendarDrafts[asset.id];this._scheduleEditor="";this.render();}),save);
    container.append(actions);
    this.nativeChargingWindowsEditor(container,asset);
  }
  nativeChargingWindowsEditor(container,asset){
    const available=Object.values(MC_DAY_NAMES).length;
    if(!available)return;
    const button=mcButton(mcTr("Allowed charging times"),()=>{
      this._windowsOpen=this._windowsOpen===asset.id?"":asset.id;
      this.render();
    });
    container.append(button);
    if(this._windowsOpen!==asset.id)return;
    const panel=mcEl("div","details");
    for(const [day,label] of Object.entries(MC_DAY_NAMES)){
      const field="charging_window_"+day;
      if(!this.ownerEntity("asset",asset.id,field)||!(this.canEditSettings()||this.residentField("asset",asset.id,field)))continue;
      const window=asset.charging_windows?.[day];
      const enabled=this.field(panel,mcTr(label),
        window?"on":"off",null,[
          ["off",mcTr("Window disabled")],["on",mcTr("Window enabled")]
        ]);
      const start=this.field(panel,mcTr(label)+" · "+mcTr("Start hour"),
        window?.start||"22:00","time");
      const end=this.field(panel,mcTr(label)+" · "+mcTr("End hour"),
        window?.end||"06:00","time");
      const save=()=>{
        if(enabled.value==="on"&&(!start.value||!end.value||
                                   start.value===end.value)){
          this._settingsFeedback={status:"rejected",
             message:"Start and end hours must differ"};
          this.render();return;
        }
        void this.nativeText("asset",asset.id,field,
          enabled.value==="on"?start.value+"-"+end.value:"");
      };
      for(const fieldNode of [enabled,start,end]){
        fieldNode.disabled=this._settingsBusy;
      }
      this.stageNativeEdit(panel,[enabled,start,end],save,!this._settingsBusy);
    }
    container.append(panel);
  }
  stageNativeEdit(container,inputs,save,enabled=true,onCancel=null){
    if(!enabled)return;
    // Native owner services remain canonical. A change is a draft, never a write.
    const revision=this.settingsRevision();
    const initial=inputs.map(input=>input.value);
    const actions=mcEl("div","dashboard-edit-actions");
    actions.setAttribute("data-native-edit-for",inputs.map(input=>input.getAttribute("id")).join(" "));
    const submit=mcButton(mcTr("Save"),async()=>{
      if(revision!==this.settingsRevision()){
        this._settingsFeedback={status:"rejected",message:"Settings changed; refresh and retry"};
        this.showEditError(container);return;
      }
      if(this._settingsBusy)return;
      submit.disabled=true;
      try{await save();}finally{if(this._settingsFeedback?.status==="rejected")submit.disabled=false;}
    });
    const cancel=mcButton(mcTr("Cancel"),()=>{if(onCancel)onCancel();else this.render();});
    submit.disabled=true;cancel.disabled=!onCancel;actions.hidden=!onCancel;
    for(const input of inputs)input.addEventListener("change",()=>{
      const changed=inputs.some((node,i)=>node.value!==initial[i]);
      this._unsavedInput=changed;submit.disabled=!enabled||!changed;cancel.disabled=!changed&&!onCancel;actions.hidden=!changed&&!onCancel;
    });
    actions.append(submit,cancel);container.append(actions);
  }
  field(container,title,value,type,choices){
    const wrapper=mcEl("div","field"),label=mcEl("label","",title);
    const input=mcEl(choices?"select":"input");
    const id="multicharge-"+title.toLowerCase().replace(/[^a-z0-9]+/g,"-")+"-"+(this._fieldSequence++);
    input.setAttribute("id",id);label.setAttribute("for",id);
    if(choices){
      for(const [key,caption] of choices){
        const opt=mcEl("option","",caption);opt.value=key;
        if(key===String(value===null||value===undefined?"":value))opt.selected=true;
        input.append(opt);
      }
    }else{
      input.setAttribute("type",type||"text");
    }
    input.value=value===undefined||value===null?"":String(value);
    wrapper.append(label,input);container.append(wrapper);
    return input;
  }
  feedback(container){
    if(!this._settingsFeedback)return;
    const result=this._settingsFeedback;
    const label=result.status==="confirmed"?"Saved":result.status==="rejected"?(result.message||"Unavailable"):"Pending";
    const node=mcIconLabel(mcEl("p","message "+(result.status==="confirmed"?"confirmed":result.status==="rejected"?"error":"pending"),label),label,result.status==="confirmed"?"check-circle-outline":result.status==="rejected"?"alert-circle-outline":"clock-outline",result.status==="confirmed"?"good":result.status==="rejected"?"bad":"warn");
    node.setAttribute("role",result.status==="rejected"?"alert":"status");
    container.append(node);
  }
  title(container,label){
    container.append(mcEl("h2","",label));
  }
  notice(container,message,bad){
    container.append(mcIconLabel(mcEl("div","notice"+(bad?" error":""),message),message,bad?"alert-circle-outline":"information-outline",bad?"bad":"quiet"));
  }
  configure(container){
    // First installation only; configured runtime never navigates out for edits.
    if(this._hass?.user?.is_admin!==true||this._data||!this._noEntry)return;
    const link=mcEl("a","action",mcTr("Install MultiCharge once in Home Assistant"));
    link.href="/config/integrations/integration/robotix_multicharge";
    link.setAttribute("aria-label",mcTr("Home Assistant"));
    container.append(link);
  }
  render(){
    // Explicit Save/Cancel/navigation may repaint; passive refresh may not.
    this._unsavedInput=false;
    this._ownerDraftDirty=null;
    this._liveUpdates=[];
    this._manualRefresh=null;
    mcLanguage=String(this._hass?.locale?.language||this._hass?.language||"en").slice(0,2).toLowerCase();
    if(!this.shadowRoot)return;
    const root=this.shadowRoot;
    const oldCard=typeof root.querySelectorAll==="function"?
      [...root.querySelectorAll("[data-mc-object]")].find(el=>{
        const rect=el.getBoundingClientRect?.();
        return rect&&rect.bottom>0&&rect.top<(globalThis.innerHeight||900);
      }):null;
    const anchor=oldCard&&this._renderedTab===this._tab?
      {id:oldCard.getAttribute("data-mc-object"),top:oldCard.getBoundingClientRect().top}:null;
    this._renderedTab=this._tab;
    const previousCharts=typeof root.querySelectorAll==="function"?[...root.querySelectorAll(".mc-apex")]:[];
    const chartStyle=previousCharts.length?root.querySelector?.("#robotix-mc-apexcharts-css"):null;
    root.replaceChildren();
    // Apex injects its stylesheet into this ShadowRoot. Reused SVGs still
    // need it after a dashboard repaint; never make a second stylesheet.
    if(chartStyle)root.append(chartStyle);
    this._fieldSequence=0;
    const style=mcEl("style");style.textContent=MC_STYLE;root.append(style);
    const shell=mcEl("section","root");
    const head=mcEl("div","heading");const heading=mcEl("div","heading-brand");
    const brand=mcEl("img");brand.setAttribute("src","/robotix_multicharge/frontend/brand/icon.png?v="+MC_FRONTEND_VERSION);
    brand.setAttribute("alt","Robotix.be");brand.setAttribute("width","64");brand.setAttribute("height","64");
    const title=mcEl("div");title.append(mcEl("h2","","MultiCharge"),mcEl("p","muted small","v"+MC_FRONTEND_VERSION));
    heading.append(brand,title);
    const headerActions=mcEl("div","row header-actions");
    const depth=mcEl("div","detail-level");depth.setAttribute("role","group");depth.setAttribute("aria-label",mcTr("Detail level"));
    for(const level of MC_DEPTHS){const button=mcButton(level,()=>this.setDetailLevel(level),level===this._detailLevel?"active":"");button.setAttribute("aria-pressed",String(level===this._detailLevel));button.disabled=this.editingInProgress();depth.append(button);}
    const refresh=mcButton("Refresh",()=>{this._historyFetchedAt=0;this._last=0;this.load();if(this._tab==="Finance & Consumption")this.refreshFinancePeriod();});
    refresh.setAttribute("data-mc-refresh","");headerActions.append(depth,refresh);
    head.append(heading,headerActions);
    shell.append(head);
    const tabs=mcEl("nav","tabs");tabs.setAttribute("aria-label","MultiCharge views");
    for(const item of MC_TABS){
      const btn=mcButton(item,()=>{
        if(!this.guardDraftNavigation())return;
        this._tab=item;
        // A main tab is a top-level destination, not the previous object drill-down.
        if(item==="Charging Plan"){
          this._filter="";this._restoredFilter=null;this.rememberViewPreferences();
        }
        this._yamlEditorOpen=false;
        this._yamlCommittedRevision=null;
        this.render();
        if(item==="Finance & Consumption")this.refreshFinancePeriod();
        const scope=item==="Charging Plan"?this._filter:"";
        if(this._queryScope!==scope||
            (["Charging Plan","Chargeable Assets","Chargers"].includes(item)&&
             this._data?.actual_history_quality==="NOT_REQUESTED")){
          if(this._loading)this._refreshPending=true;else{this._last=0;this.load();}
        }else if(["Overview","Settings"].includes(item)&&this._displayRefreshPending){
          // Coalesce skipped display evidence with the existing timer. A
          // display-only catch-up must not block an immediate plan drill-down.
          this._displayRefreshPending=false;this.scheduleSourceRefresh();
        }
      });
      btn.setAttribute("aria-selected",String(this._tab===item));
      tabs.append(btn);
    }
    shell.append(tabs);
    if(this._loading&&!this._data)this.notice(shell,"Loading",false);
    if(this._error){
      this.notice(shell,this._noEntry?mcTr("Unavailable"):
        "Connection interrupted · "+this._error+(this._data?" · Last available data (read-only)":""),
        true);
      if(this._noEntry)this.configure(shell);
    }else if(!this._data&&!this._loading){
      this.notice(shell,"Unavailable",true);
    }
    if(this._data){
      if(this._data.saved_configuration_revision)this.notice(shell,mcTr("Saved · waiting for safe application"),false);
      if(this._tab==="Overview")this.overview(shell);
      if(this._tab==="Charging Plan")this.plan(shell);
      if(this._tab==="Chargeable Assets")this.assets(shell);
      if(this._tab==="Chargers")this.chargers(shell);
      if(this._tab==="Finance & Consumption")this.finance(shell);
      if(this._tab==="Settings")this.settings(shell);

    }
    root.append(shell);
    // Only grouped owner drafts own these inputs. Explicit command and
    // Refresh buttons remain available; other navigation must not discard them.
    shell.addEventListener("click",event=>{
      if(!this._ownerDraftDirty)return;
      const button=event.target?.closest?.("button");
      if(!button||button.hasAttribute("data-mc-live-command")||button.hasAttribute("data-mc-refresh")||this._ownerDraftDirty.wrapper.contains(button)&&!button.closest(".dashboard-danger"))return;
      event.preventDefault();event.stopImmediatePropagation();this.guardDraftNavigation();
    },true);
    if(typeof root.querySelectorAll==="function"){
      for(const plot of root.querySelectorAll(".mc-apex")){
        const existing=previousCharts.find(old=>old._mcApex&&old._mcSignature===plot._mcSignature&&typeof plot.replaceWith==="function");
        if(existing){
          previousCharts.splice(previousCharts.indexOf(existing),1);
          if(plot._mcLegend&&existing._mcLegend)plot._mcLegend.replaceWith(existing._mcLegend);
          plot.replaceWith(existing);
        }
      }
    }
    for(const old of previousCharts)mcDisposeChart(old);
    if(this._tab==="Charging Plan")mcSchedulePlanAlignment(root);
    if(anchor&&typeof root.querySelectorAll==="function"){
      const replacement=[...root.querySelectorAll("[data-mc-object]")].find(
        node=>node.getAttribute("data-mc-object")===anchor.id);
      if(replacement){
        const delta=replacement.getBoundingClientRect().top-anchor.top;
        if(Math.abs(delta)>1){
          let parent=this;
          while(parent){
            if(parent.scrollHeight>parent.clientHeight+1&&
                /auto|scroll/.test(globalThis.getComputedStyle?.(parent)?.overflowY||"")){
              parent.scrollTop+=delta;break;
            }
            parent=parent.parentElement||parent.getRootNode?.().host;
          }
          if(!parent)globalThis.scrollBy?.(0,delta);
        }
      }
    }
  }
  overview(container){
    const d=this._data,c=d.configuration||{},assets=c.assets||[],chargers=c.chargers||[];
    this.title(container,"Charging overview");
    const sources=(d.observations||{}).sources||{};
    const priced=sources.current_price||{};
    const currentPrice=priced.quality==="ok"?mcCurrency(priced.value,priced.currency,{maximumFractionDigits:4}):null;
    const priceLabel=currentPrice!==null?currentPrice+"/kWh":"Unavailable";
    const priceKind=priced.basis==="variable_reference"?
      "Variable reference price":priced.basis==="spot"?
        "Spot price":"Current price";
    // The Controller owns all aggregate counts and coverage. A missing
    // native source must not become a browser-derived zero.
    const aggregate=d.live||{};
    const count=value=>Number.isFinite(value)?String(value):mcTr("Unknown");
    const power=value=>Number.isFinite(value)?value.toFixed(2)+" kW":mcTr("Unknown");
    const active=aggregate.charging_chargers;
    const metrics=mcEl("div","grid");
    for(const [key,value,source] of [
      ["Actual power",power(aggregate.actual_power_kw)],
      [priceKind,priceLabel],
      ["Solar production",mcValue(sources.solar_power," kW"),sources.solar_power],
      ["Home consumption",mcValue(sources.home_power," kW"),sources.home_power],
      ["Grid power",mcValue(sources.grid_power," kW"),sources.grid_power]
    ]){const tone=(source&&source.quality!=="ok")||value==="Unknown"||value==="Unavailable"?"quiet":
        key==="Solar production"?"solar":key==="Actual power"&&active>0?"good":"";
      const el=mcMetric(key,value,"",tone);
      if(key==="Actual power"){
        const display=el.children[1];
        const coverage=mcEl("p","muted small");
        coverage.setAttribute("data-observed-power","");
        el.append(coverage);
        this.liveUpdate(()=>{
          const live=this._data.live||{};
          const partial=!Number.isFinite(live.actual_power_kw)&&
            Number.isFinite(live.observed_power_subtotal_kw)&&
            Number.isInteger(live.observed_power_chargers)&&live.observed_power_chargers>0&&
            Number.isInteger(live.configured_chargers)&&live.observed_power_chargers<live.configured_chargers;
          // Show the existing qualified subtotal, not a fabricated complete
          // site total. Never use it to authorize a physical command.
          display.textContent=power(partial?live.observed_power_subtotal_kw:live.actual_power_kw);
          coverage.hidden=!partial;
          coverage.textContent=partial?mcTr("Partial coverage"):"";
          const explanation=partial?mcTr("Partial coverage")+" · "+
            live.observed_power_chargers+" / "+live.configured_chargers:"";
          el.setAttribute("title",explanation);
          display.setAttribute("aria-label",display.textContent+(explanation?" · "+explanation:""));
        });
      }
      if(source&&source.quality!=="ok"){
        const last=source.last_reported_value;
        const explanation=mcReason(source.reason);
        el.setAttribute("title",explanation);
        if(typeof last==="number")el.append(mcEl("p","muted small",mcTr("Last reported")+" "+last+" kW"));
      }
      metrics.append(el);
    }
    const mode=(c.controller||{}).mode||"Off";
    const chips=mcEl("div","site-actions");chips.append(mcEl("p","site-mode-label",mcTr("Charging mode")+" · "+mcTr(mode)));
    for(const item of this.canEditSettings()?MC_MODES:[]){
      const button=mcButton(item,()=>this.nativeSelect("controller",(c.controller||{}).id,"mode",item));
      button.disabled=this._settingsBusy||item===mode||!this.ownerEntity("controller",(c.controller||{}).id,"mode");
      button.title=mcTr("Charging mode");
      if(item===mode)button.className="active";
      chips.append(button);
    }
    const site=mcEl("section","card charging-site-overview");
    const primary=mcEl("div","grid site-metrics"),technical=mcEl("div"),live=mcEl("div","grid"),folds=mcEl("div");
    const cells=Array.from(metrics.children);
    const limit=c.controller?.max_power_kw;
    if(Number.isFinite(limit))cells[0].append(mcEl("p","muted small",mcTr("Maximum group power")+" · "+limit.toFixed(2)+" kW"));
    cells.slice(0,2).forEach(cell=>primary.append(cell));cells.slice(2).forEach(cell=>live.append(cell));
    technical.append(live);
    site.append(mcEl("h3","",mcTr("Charging site")),primary);
    const counts=mcEl("div","row site-counts");
    for(const [name,field,observedField,coverageField] of [
      ["Managed chargers","active_chargers"],
      ["Connected chargers","connected_chargers","observed_connected_chargers","observed_connection_chargers"],
      ["Charging now","charging_chargers","observed_charging_chargers","observed_power_chargers"]
    ]){
      const label=mcEl("span","muted small");
      const renderCount=()=>{
        const live=this._data.live||{},current=live[field],observed=live[observedField],known=live[coverageField],configured=live.configured_chargers;
        const limit=this._data.configuration?.controller?.max_parallel;
        const partial=!Number.isFinite(current)&&Number.isInteger(observed)&&Number.isInteger(known)&&
          Number.isInteger(configured)&&known>0&&known<configured&&observed>=0&&observed<=known;
        label.textContent=mcTr(name)+" · "+count(partial?observed:current)+
          (field==="charging_chargers"&&Number.isFinite(current)&&Number.isFinite(limit)?" / "+limit:"")+
          (partial?" · "+mcTr("Partial coverage"):"");
        const explanation=partial?mcTr("Partial coverage")+" · "+known+" / "+configured:"";
        label.setAttribute("title",explanation);
        label.setAttribute("aria-label",label.textContent+(partial?" ("+known+" / "+configured+")":""));
      };
      counts.append(label);this.liveUpdate(renderCount);
    }
    const finance=mcEl("div","grid site-finance");
    this.financialSummary(finance,"controller","site",folds);
    site.append(finance,counts,chips);
    site.append(...Array.from(folds.children));
    const ctl=c.controller||{};
    const configRows=mcEl("div","configuration-rows");
    configRows.append(mcEl("h4","","Charging configuration"));
    for(const [field,label] of [["max_power_kw","Maximum group power"],["max_parallel","Maximum parallel chargers"],["power_adjustment_interval_minutes","Power adjustment interval"],["mode","Charging strategy"],["phase_limits_a","Electrical limits"]])
      mcPair(configRows,mcTr(label),mcOwnerReadValue(ctl[field],field,d.timezone));
    if(this.canEditSettings())configRows.append(mcButton("Settings",()=>{
      this._tab="Settings";this._settingsOpen="Safety & limits";this.render();
    }));
    technical.append(configRows);
    const sourcesPanel=mcEl("div","configuration-rows");
    for(const [,fields] of MC_OWNER_GROUPS.controller.filter(([title])=>title==="Sources & bindings"))
      for(const field of fields)mcPair(sourcesPanel,mcTr(MC_OWNER_NAMES[field]||field),MC_EDIT_SOURCE_DOMAINS[field]&&ctl[field]?mcEntityReference(ctl[field]):mcOwnerReadValue(ctl[field],field,d.timezone));
    if(this.canEditSettings())sourcesPanel.append(mcButton("Sources & bindings",()=>{
      this._tab="Settings";this._settingsOpen="Sources & bindings";this.render();
    }));
    this.disclosure(technical,"site:source-bindings","Sources & bindings",sourcesPanel);
    this.disclosure(site,"site:energy","Site energy & technical details",technical);
    container.append(site);
    this.feedback(container);
    const assetHeader=mcEl("div","row");
    assetHeader.append(mcEl("h3","",mcTr("Chargeable Assets")));
    if(this.canEditSettings()&&this._assetEditor!=="new")
      assetHeader.append(mcButton(mcTr("Add guest or vehicle"),()=>{
        this._assetEditor="new";this.render();
      }));
    container.append(assetHeader);this.assetCreate(container);
    const assetCards=mcEl("div","object-grid");container.append(assetCards);
    for(const a of assets){
      const {card,charger}=this.assetCard(a,chargers,true);
      // Keep direct contextual access to the full owner without duplicating its inventory.
      card.append(mcButton("Asset settings",()=>{this._tab="Chargeable Assets";this._focusAsset=a.id;this._open="asset:"+a.id;this.render();}));
      if(this.compactOwner(charger,a))card.className+=" compact-owner";
      assetCards.append(card);
    }
    if(!assets.length&&chargers.length)this.notice(container,"No vehicles",false);
    // A standalone socket/anonymous charging session has no asset card.
    // Keep its physical owner actionable without duplicating assigned cards
    // or the asset-first assignment editor.
    const standalone=chargers.filter(ch=>!assets.some(a=>a.id===ch.asset));
    if(standalone.length){
      container.append(mcEl("h3","",mcTr("Chargers")));
      const cards=mcEl("div","object-grid");
      for(const charger of standalone)cards.append(this.overviewChargerCard(charger));
      container.append(cards);
    }
    const next=mcEl("div","card");next.setAttribute("data-mc-next-action","");next.append(mcEl("h3","","Next action"));
    const nextHeadline=mcEl("div");next.append(nextHeadline);
    this.liveUpdate(()=>{
      const current=this._data,currentChargers=current.configuration?.chargers||[],currentAssets=current.configuration?.assets||[];
      const now=Date.now();
      const drawing=currentChargers.filter(ch=>current.charger_states?.[ch.id]?.operational_status?.status==="charging");
      const nextSlot=(current.slots||[]).filter(slot=>Number.isFinite(slot.proposed_power_kw)&&slot.proposed_power_kw>0&&Date.parse(slot.end)>now&&
        !drawing.some(ch=>ch.id===slot.charger_id)&&!current.active_sessions?.[slot.charger_id]).sort((a,b)=>Date.parse(a.start)-Date.parse(b.start))[0];
      const nextCharger=currentChargers.find(ch=>ch.id===nextSlot?.charger_id);
      const nextText=nextSlot&&current.status!=="unavailable"?mcTr("Next planned session")+" · "+(nextCharger?.name||nextSlot.charger_id)+" · "+mcTime(nextSlot.start,current.timezone):null;
      if(drawing.length){
        const headlines=drawing.map(ch=>{
          const state=current.charger_states[ch.id];
          const asset=state.asset_operational_status?.status==="charging"?currentAssets.find(a=>a.id===ch.asset):null;
          const goal=current.goal_assessments?.[ch.id];
          const finish=asset&&goal?.asset_id===asset.id&&!goal.conditional&&
            ["planned","achievable"].includes(goal.status)&&Date.parse(goal.planned_finish_at)>now
            ?" · "+mcTr("Planned finish")+" "+mcTime(goal.planned_finish_at,current.timezone):"";
          return mcEl("p","",mcTr("Charging")+" · "+(asset?.name||ch.name)+finish);
        });
        if(nextText)headlines.push(mcEl("p","small",nextText));
        nextHeadline.replaceChildren(...headlines);
        return;
      }
      const normalIdle=new Set(["USER_PAUSED","DISCONNECTED","NO_ASSIGNED_ASSET","TARGET_MET","CHARGER_INACTIVE"]);
      const hasBlocker=currentChargers.some(ch=>current.charger_states?.[ch.id]?.operational_status?.status==="problem")||Object.entries(current.reasons||{}).some(([uid,reason])=>reason!=="PROPOSED"&&!normalIdle.has(reason)&&currentChargers.some(ch=>ch.id===uid&&ch.asset));
      nextHeadline.replaceChildren(mcEl("p","",!currentChargers.length?"Configure a charger to begin":current.status==="unavailable"&&hasBlocker?"Not ready":nextText||"No active plan"));
    });
    if(!chargers.length&&this.canEditSettings())
      next.append(mcButton(mcTr("Add charger"),()=>{
        this._tab="Chargers";this._createCharger=true;this.render();
      }));
    const reasons=Object.entries(d.reasons||{}).filter(([key,val])=>val!=="PROPOSED"&&val!=="TARGET_MET"&&(chargers.find(ch=>ch.id===key)?.asset||d.charger_states?.[key]?.operational_status?.status==="problem"));
    for(const [key,val] of reasons){
      const charger=chargers.find(x=>x.id===key);
      if(!charger)continue;
      const asset=assets.find(a=>a.id===charger.asset);
      // The same goal reason is already visible and actionable on its card.
      if(asset&&d.goal_assessments?.[key]?.asset_id===asset.id&&
          d.goal_assessments[key].reason===val&&d.charger_states?.[key]?.operational_status?.status!=="problem")continue;
      const row=mcEl("div","row");row.append(mcEl("span","small",(asset?.name||charger.name)+" · "+mcReason(val)));
      if(this.canEditSettings()&&["PRICE_UNAVAILABLE","SOLAR_UNAVAILABLE","BINDING_CAPACITY_UNAVAILABLE"].includes(val))
        row.append(mcButton("Sources & bindings",()=>{this._tab="Settings";this._settingsOpen="Sources & bindings";this.render();}));
      else if(this.canEditSettings()&&d.charger_states?.[key]?.operational_status?.status==="problem")
        row.append(mcButton("Details",()=>{this._tab="Chargers";this._open="charger:"+key;this._folds["charger:"+key+":states"]=true;this.render();}));
      next.append(row);
    }
    container.insertBefore?.(next,assetHeader)||container.append(next);
  }
  overviewChargerCard(charger){
    const card=mcEl("div","card object-card topic-card");
    card.setAttribute("data-mc-object","charger:"+charger.id);
    const header=mcEl("div","row");
    header.append(mcIconLabel(mcEl("h3","",charger.name),charger.name,charger.kind==="on_off"?"power-socket-eu":"ev-station"),this.operationalIndicator(charger));
    card.append(header);
    this.controlLabel(card,charger);
    this.actualPower(card,charger);
    const folds=mcEl("div");
    this.financialSummary(card,"charger",charger.id,folds);
    const controls=mcEl("div","topic-actions charge-controls");
    this.chargingQuickActions(controls,charger);
    if(controls.children.length){const block=mcEl("div","topic-quick");block.append(controls);card.append(block);}
    this.manualChargingPanel(card,charger);
    this.chargingCommandFeedback(card,charger);
    this.activeSessionDetails(card,charger);
    this.observedChargerActivity(card,charger);
    card.append(...Array.from(folds.children));
    card.append(mcButton("Charger settings",()=>{
      this._tab="Chargers";this._open="charger:"+charger.id;this.render();
    }));
    if(this.compactOwner(charger))card.className+=" compact-owner";
    return card;
  }
  plan(container){
    const d=this._planPerspective?{...this._data,plan_view_dimension:this._planPerspective}:this._data;
    const c=d.configuration||{},controller=c.controller||{};
    const cars=c.assets||[],chargers=c.chargers||[];
    const labelMode=controller.plan_label_mode||"both";
    const colorBy=controller.plan_color_by||"vehicle";
    const forecastVisible=controller.show_indicative_forecast!==false;
    this.title(container,"Charging plan");
    if(d.actual_history_quality==="HISTORY_LOADING")container.append(mcEl("p","muted small",mcTr("Measured history loading · live planning available")));
    else if(d.history_snapshot_at)container.append(mcEl("p","muted small",mcTr("Measured history as of")+" · "+mcTime(d.history_snapshot_at,d.timezone)));
    if(!chargers.length){
      this.notice(container,"No charging points",false);
      this.configure(container);
      return;
    }
    const day=mcEl("div","controls");
    for(const chosen of ["today","tomorrow","both"]){
      const b=mcButton(chosen==="today"?"Today":chosen==="tomorrow"?"Tomorrow":"48h",()=>{
        this.selectViewRange(chosen);
      },this._day===chosen?"active":"");
      day.append(b);
    }
    const filter=mcEl("select");
    filter.setAttribute("aria-label","Filter by charger or vehicle");
    // A view selection is not an unsaved Config Entry edit.
    filter.setAttribute("data-mc-view-select","range");
    for(const [value,title] of [["","All chargers"],
      ...chargers.map(x=>["charger:"+x.id,x.name]),
      ...cars.map(x=>["asset:"+x.id,x.name+" (vehicle)"])]){
      const o=mcEl("option","",title);o.value=value;
      o.selected=this._filter===value;filter.append(o);
    }
    filter.value=this._filter;
    filter.addEventListener("change",()=>{
      if(!this.selectViewRange(this._day,filter.value))filter.value=this._filter;
    });
    day.append(filter);
    if(this._filter)day.append(mcButton("All chargers",()=>this.selectViewRange(this._day,"")));
    const perspective=mcEl("select");
    perspective.setAttribute("aria-label",mcTr("Group by"));
    perspective.setAttribute("title",mcTr("Group by"));
    perspective.setAttribute("data-mc-view-select","perspective");
    for(const [value,title] of [["vehicle","Vehicle"],["charger","Charger"]]){
      const option=mcEl("option","",mcTr(title));option.value=value;perspective.append(option);
    }
    perspective.value=mcPlanDimension(d);
    perspective.addEventListener("change",()=>{
      if(!this.guardDraftNavigation()){perspective.value=mcPlanDimension(d);return;}
      this._planPerspective=perspective.value;this.render();
    });
    day.append(perspective);
    container.append(day);
    const visibleCosts=[[d.view_planned_cost,"Planned charging cost"],
        [forecastVisible?d.view_indicative_cost:null,"Indicative charging cost"]]
      .filter(([row])=>row&&row.quality!=="no_planned_energy");
    const economics=!this._filter&&d.economics?.expected_energy_kwh>0?d.economics:null;
    if(visibleCosts.length||economics){
      const costs=mcEl("section","card");
      for(const [row,label] of visibleCosts)this.planCostLine(costs,row,label);
      if(economics)this.planEconomicLine(costs,economics);
      container.append(costs);
    }
    const selectors=mcEl("div","configuration-rows");
    this.contextualField(selectors,"controller",{...controller,plan_label_mode:labelMode},"plan_label_mode","Show labels");
    this.contextualField(selectors,"controller",{...controller,plan_color_by:colorBy},"plan_color_by","Color by");
    this.contextualField(selectors,"controller",{...controller,show_indicative_forecast:forecastVisible},"show_indicative_forecast","Indicative forecasting");
    this.feedback(container);
    const rows=d.slots||[],forecast=forecastVisible?(d.forecast_slots||[]):[];
    const measured=d.actual_slots||[],assumptions=d.forecast_assumptions||{};
    const from=new Date(d.start).getTime(),until=new Date(d.end).getTime();
    const count=Math.max(1,Math.ceil((until-from)/900000));
    const width=820, x0=105, yRows=[28,54,80,106], height=14;
    const scene=mcEl("div");
    const shown=chargers.filter(item=>{
      if(!this._filter)return true;
      if(this._filter==="charger:"+item.id)return true;
      if(!this._filter.startsWith("asset:"))return false;
      const assetId=this._filter.slice(6);
      return item.asset===assetId ||
        [...rows,...forecast,...measured].some(s=>
          s.charger_id===item.id&&s.asset_id===assetId);
    });
    const selectedGoal=this._filter.startsWith("asset:")?
      Object.values(d.goal_assessments||{}).find(goal=>goal.asset_id===this._filter.slice(6)&&
        (!goal.conditional||forecastVisible)):null;
    container.append(mcCombinedChargingChart(d,shown,rows,measured,forecastVisible?forecast:[],this._folds["plan:technical"]===true,selectedGoal));
    const technicalToggle=mcButton(this._folds["plan:technical"]?"Actual and planned charging":"Proposed / accepted / measured",()=>{this._folds["plan:technical"]=!this._folds["plan:technical"];this.render();});
    selectors.append(technicalToggle);
    const key=mcEl("div","legend");
    for(const phrase of ["Proposed","Accepted","Measured","Indicative"])key.append(mcEl("span","",phrase));
    selectors.append(key);
    this.disclosure(container,"plan:options","Chart options",selectors);
    if(!d.price_slots?.length){
      const msg=mcEl("div","card");msg.append(mcEl("p","muted small",mcTr("Future tariff intervals")+" · "+mcReason(d.observations?.sources?.tariff_quality||"SOURCE_NOT_SELECTED")));
      if(this.canEditSettings())msg.append(mcButton("Sources & bindings",()=>{this._tab="Settings";this._settingsOpen="Sources & bindings";this.render();}));
      container.append(msg);
    }
    const tomorrowQuality=d.observations?.sources?.tariff_tomorrow_quality;
    if(tomorrowQuality&&tomorrowQuality!=="OK"){
      const msg=mcEl("div","card");
      msg.append(mcEl("p","muted small",mcTr("Tomorrow")+" · "+mcTr("Future tariff intervals")+" · "+mcReason(tomorrowQuality)));
      container.append(msg);
    }
    container.append(mcEl("h3","",mcTr("Charging per vehicle and charger")));
    const values=[["proposed_power_kw",rows,"Proposed"],
      ["accepted_power_kw",rows,"Physically accepted"],
      ["actual_power_kw",measured,"Measured physical"],
      ["indicative_power_kw",forecast,"Indicative only"]];
    for(const charger of shown){
      const activeRows=rows.filter(s=>s.charger_id===charger.id);
      const previewRows=forecast.filter(s=>s.charger_id===charger.id);
      const actualRows=measured.filter(s=>s.charger_id===charger.id);
      const selected=cars.find(a=>a.id===charger.asset);
      const hasData=activeRows.length||previewRows.length||actualRows.length;
      const card=mcEl("section","plan-lane");
      const label=mcEl("div","row");
      const historicalAssetId=this._filter.startsWith("asset:")?
        this._filter.slice(6):null;
      const pastOnly=historicalAssetId&&charger.asset!==historicalAssetId;
      const historicAsset=cars.find(a=>a.id===historicalAssetId);
      const vehicleLabel=pastOnly?
        (historicAsset?historicAsset.name:historicalAssetId)+" (historical)":
        selected?selected.name:"No vehicle selected";
      const source=(d.observations||{}).chargers?.[charger.id]?.connected;
      const identity=(d.connection_identity||{})[charger.id];
      const verified=selected&&identity?.asset_id===selected.id;
      const plugged=source&&source.quality==="ok"?
        source.value?(verified?mcTr("Connected"):
          mcTr("Connected")+" · "+mcTr("Vehicle unknown")):
        mcTr("Disconnected"):mcTr("Connection unknown");
      const fullName=charger.name+" · "+mcTr(vehicleLabel);
      const color=mcPlanOwnerColor(d,pastOnly?historicalAssetId:charger.asset,charger.id);
      const lhs=mcEl("div","plan-key");
      const swatch=mcEl("span","plan-swatch");swatch.style.background=color;
      lhs.append(swatch,mcEl("strong","",fullName));
      if(!pastOnly)lhs.append(this.operationalIndicator(charger,selected||null));
      const plugLabel=mcEl("span","muted small",plugged);
      this.liveUpdate(()=>{
        const current=this._data.observations?.chargers?.[charger.id]?.connected;
        const assigned=this._data.connection_identity?.[charger.id]?.asset_id;
        const status=this._data.charger_states?.[charger.id];
        plugLabel.textContent=(current?.quality==="ok"?
          current.value?(selected&&assigned===selected.id?mcTr("Connected"):mcTr("Connected")+" · "+mcTr("Vehicle unknown")):mcTr("Disconnected"):
          mcTr("Connection unknown"))+(status?.activation==="inactive"?" · "+mcTr("Inactive"):"");
      });
      label.append(lhs,plugLabel);card.append(label);
      const readback=(d.observations||{}).assets?.[selected?.id]||{};
      const next=activeRows.find(item=>typeof item.proposed_power_kw==="number"&&
        Date.parse(item.end)>Date.now());
      const previewNext=previewRows.find(item=>typeof item.indicative_power_kw==="number"&&Date.parse(item.end)>Date.now());
      const reason=(d.reasons||{})[charger.id];
      const shortfall=(d.shortfall_kwh||{})[charger.id];
      const summary=mcEl("p","small lane-summary",
        mcTr("Battery")+" "+mcValue(readback.soc,"%")+" · "+
        mcTr("Target")+" "+(selected?.target_soc===undefined?mcTr("Not set"):
          selected.target_soc+"%")+" · "+mcTr("Ready By")+" "+
        mcTime(readback.next_ready_by??selected?.ready_by,d.timezone)+
        (next?" · "+mcTr("Next charge")+" "+
          mcTime(next.start,d.timezone)+" · "+next.proposed_power_kw+" kW":""));
      const hasGoal=!pastOnly&&selected&&d.goal_assessments?.[charger.id]?.asset_id===selected.id;
      if(!pastOnly&&selected){
        // The lane heading already owns charger identity and connection.
        this.vehicleSummary(card,selected,charger,false);
        this.goalAssessment(card,selected,charger);
      }
      else if(pastOnly)card.append(summary);
      else if(this.canEditSettings()&&this.ownerEntity("charger",charger.id,"asset")){
        // Navigate to the existing native Charger assignment editor.
        // Never change a historical attribution or add a plan-side writer.
        const assign=mcButton(mcTr("Edit")+" "+mcTr("Selected vehicle"),()=>{
          if(!this.guardDraftNavigation()||this._unsavedInput)return;
          this._tab="Chargers";this._editingField="charger:"+charger.id+":asset";
          this.render();
          if(this._queryScope){if(this._loading)this._refreshPending=true;else void this.load();}
        });
        assign.setAttribute("data-plan-assignment",charger.id);
        card.append(assign);
      }
      if(typeof shortfall==="number"&&shortfall>0&&!d.goal_assessments?.[charger.id])
        card.append(mcEl("p","plan-caution",mcTr("Shortfall")+" · "+
          shortfall.toFixed(2)+" kWh"));
      if(reason&&reason!=="PROPOSED"&&reason!=="TARGET_MET"&&
          (!hasGoal||d.goal_assessments[charger.id].reason!==reason))
        card.append(mcEl("p","plan-caution",mcReason(reason)));
      if(!assumptions[charger.id]&&forecastVisible&&d.forecast_reasons?.[charger.id]&&d.forecast_reasons[charger.id]!==reason)
        card.append(mcEl("p","plan-caution",mcTr("Indicative")+" · "+mcReason(d.forecast_reasons[charger.id])));
      if(actualRows.some(row=>row.asset_provenance!=="confirmed_closed_session"&&
          Number.isFinite(row.actual_power_kw)&&row.actual_power_kw>0))
        card.append(mcEl("p","muted small",
          mcTr("Measured power is attributed to this charger; vehicle may be unknown")));
      const laneKey="plan:compact:"+charger.id;
      const relevant=[...activeRows,...previewRows,...actualRows].some(row=>
        [row.proposed_power_kw,row.accepted_power_kw,row.indicative_power_kw,row.actual_power_kw].some(v=>Number.isFinite(v)&&v>0));
      const active=Boolean(d.active_sessions?.[charger.id])||
        d.charger_states?.[charger.id]?.operational_status?.status==="charging";
      const problem=d.charger_states?.[charger.id]?.operational_status?.status==="problem";
      // Keep actionable/assigned demand visible; zero-only history does not
      // turn an unused socket into an expanded chart.
      const compactLane=!this._filter&&!active&&!problem&&!relevant&&
        !(selected&&source?.quality==="ok"&&source.value===true);
      const chartSlot=mcEl("div","lane-chart");
      const mountLane=()=>{if(hasData&&!chartSlot.children.length)chartSlot.append(mcApexLane(d,charger,activeRows,actualRows,previewRows,this._folds["plan:technical"]===true));};
      const unmountLane=()=>{for(const plot of chartSlot.querySelectorAll?.(".mc-apex")||[])mcDisposeChart(plot);chartSlot.replaceChildren();};
      let chartFold;
      if(!hasData)card.append(mcEl("p","muted small","No qualified slots for this day."));
      else{
        const chartKey="plan:chart:"+charger.id;
        chartFold=this.disclosure(card,chartKey,"Charging plan",chartSlot);
        if(chartFold.open&&(!compactLane||this._folds[laneKey]))mountLane();
        chartFold.addEventListener("toggle",()=>{
          this._folds[chartKey]=chartFold.open;
          if(chartFold.open&&(!compactLane||this._folds[laneKey]))mountLane();
          else unmountLane();
          mcSchedulePlanAlignment(this.shadowRoot);
        });
      }
      if(assumptions[charger.id]&&forecastVisible&&(!hasGoal||!d.goal_assessments[charger.id].conditional)){
        if(previewNext)card.append(mcEl("p","small",mcTr("Indicative")+" · "+mcTime(previewNext.start,d.timezone)+" · "+previewNext.indicative_power_kw+" kW"));
        const forecastReason=d.forecast_reasons?.[charger.id];
        if(forecastReason&&forecastReason!=="PROPOSED")card.append(mcEl("p","plan-caution",mcReason(forecastReason)));
        const item=assumptions[charger.id];
        card.append(mcEl("p","plan-caution",mcTr("Indicative")+" · "+
          (item.assumption==="IF_ACTIVATED"?mcTr("If activated"):item.assumption==="IF_CONNECTED_NOW"?mcTr("If connected now"):
            item.assumption==="IF_SELECTED_VEHICLE_CONFIRMED"?mcTr("If selected vehicle is confirmed"):
            item.assumption==="IF_CAPABILITY_VERIFIED"?mcTr("If charger capability is verified"):
            mcTr("Expected")+" "+mcTime(item.assumed_connection_at,d.timezone))+
          " · "+mcTr("Not reserved")));
      }
      if(compactLane){
        const compact=mcEl("section","compact-plan-lane");
        const fold=this.disclosure(compact,laneKey,fullName,card,plugged+(next?" · "+mcTr("Next charge")+" "+mcTime(next.start,d.timezone):""));
        if(!pastOnly)fold.children[0].append(this.operationalIndicator(charger,selected||null));
        fold.addEventListener("toggle",()=>{
          this._folds[laneKey]=fold.open;
          if(fold.open&&chartFold?.open)mountLane();
          else unmountLane();
          mcSchedulePlanAlignment(this.shadowRoot);
        });
        scene.append(compact);
      }else scene.append(card);
    }
    if(!shown.length)this.notice(scene,"No data",false);
    container.append(scene);
    const groups=Object.entries(assumptions).filter(([id,meta])=>
      forecastVisible&&(!this._filter||this._filter==="charger:"+id||
        this._filter==="asset:"+meta.asset_id));
    if(groups.length){
      const forecastInfo=mcEl("div","plan-summary");
      forecastInfo.append(mcEl("h3","",mcTr("Indicative")+" · "+mcTr(groups.every(([id,meta])=>meta.physically_connected===false||(d.observations?.chargers?.[id]?.connected?.quality==="ok"&&d.observations.chargers[id].connected.value===false))?"Disconnected":"Not reserved")));
      for(const [chargerId,meta] of groups){
        const obj=chargers.find(c=>c.id===chargerId);
        const car=cars.find(a=>a.id===meta.asset_id);
        const result=(d.forecast_reasons||{})[chargerId];
        const window=forecast.filter(s=>s.charger_id===chargerId);
        forecastInfo.append(mcEl("p","small",
          (car?car.name:meta.asset_id)+" · "+(obj?obj.name:chargerId)+
          " · "+(window.length?window.length+" × 15 min":mcTr("Unavailable"))+
          (result?" · "+mcReason(result):"")));
      }
      container.append(forecastInfo);
    }
    if(!measured.some(row=>typeof row.actual_power_kw==="number")){
      this.notice(container,"Measured power unavailable",false);
    }
    const next=mcEl("div","card");
    next.append(mcEl("h3","","Next planned session"));
    const upcoming=rows.filter(s=>Number.isFinite(s.proposed_power_kw)&&s.proposed_power_kw>0&&Date.parse(s.end)>Date.now())
      .sort((a,b)=>Date.parse(a.start)-Date.parse(b.start))[0];
    next.append(mcEl("p","",upcoming?
      mcPlanName(upcoming,c,labelMode)+" · "+mcTime(upcoming.start,d.timezone)+
      " · "+upcoming.proposed_power_kw+" kW":
      "No active plan"));
    // The owning lane already exposes its actual reason and recovery action.
    container.append(next);
  }
  // One visible resident-readable goal control, one authorized atomic
  // settings transaction. Unsubmitted drafts are local form state only.
  chargerQuickSelection(container,charger){
    // Native Charger Device owns the only relationship. Open the existing
    // staged editor explicitly, without exposing permanent form chrome.
    const entity=this.ownerEntity("charger",charger.id,"asset");
    const select=mcEl("select","quick-vehicle-select");
    select.setAttribute("data-quick-assignment",charger.id);
    select.setAttribute("aria-label",mcTr("Selected vehicle")+" · "+charger.name);
    const assets=this._data?.configuration?.assets||[];
    const state=entity?this._hass?.states?.[entity]:null;
    // Native entity and read-only plan project the SAME owner mapping.
    const mapping=this._data?.asset_selection_options||state?.attributes?.asset_ids_by_option;
    const options=mapping?Object.keys(mapping):[];
    const selected=assets.find(a=>a.id===charger.asset);
    const expected=options.find(label=>mapping[label]===(charger.asset||null));
    const current=expected??selected?.name??"none";
    for(const option of options){
      const item=mcEl("option","",option==="none"?
        mcTr("No vehicle"):option);
      item.value=option;select.append(item);
    }
    select.value=options.includes(current)?current:"none";
    select.disabled=!this.canEditSettings()||!entity||!mapping||this._settingsBusy;
    const wrap=mcEl("div","quick-assignment");
    const label=mcEl("label","",mcTr("Selected vehicle"));
    const id="mc-vehicle-"+charger.id.replace(/[^a-z0-9_-]/gi,"-");
    select.setAttribute("id",id);label.setAttribute("for",id);
    const key="charger:"+charger.id+":asset";
    wrap.append(label);
    if(this._editingField===key&&this.canEditSettings()&&entity){
      wrap.append(select);
      const close=()=>{this._editingField="";this.render();};
      if(this._pendingNative?.entity===entity){
        select.disabled=true;
        wrap.append(mcEl("p","pending small",mcTr("Awaiting native state")),mcButton("Close",close));
      }else this.stageNativeEdit(wrap,[select],async()=>{
        const liveMap=this._data?.asset_selection_options||this._hass?.states?.[entity]?.attributes?.asset_ids_by_option;
        if(!mapping||!liveMap||!Object.hasOwn(mapping,select.value)||!Object.hasOwn(liveMap,select.value)||
           mapping[select.value]!==liveMap[select.value]){
          this._settingsFeedback={status:"rejected",message:"Settings changed; refresh and retry"};
          this.showEditError(wrap);return;
        }
        await this.nativeSelect("charger",charger.id,"asset",select.value,wrap);
        if(this._settingsFeedback?.status==="confirmed")close();
      },!select.disabled,close);
    }else{
      wrap.append(mcEl("strong","owner-field-value",current==="none"?mcTr("No vehicle"):current));
      if(this.canEditSettings()&&entity){
        const edit=mcButton("Edit",()=>{this._editingField=key;this.render();});
        edit.setAttribute("data-edit-assignment",charger.id);edit.setAttribute("aria-label",mcTr("Edit")+" "+mcTr("Selected vehicle")+" · "+charger.name);
        edit.disabled=this._settingsBusy;wrap.append(edit);
      }
    }
    if(!entity)wrap.append(mcEl("span","muted small",
      mcTr("Native vehicle selection unavailable")));
    container.append(wrap);
  }
  disclosure(container,key,title,content,hint=""){
    // Native <details>/<summary> provides browser keyboard semantics and
    // independent compact disclosure, without an alternate page or state store.
    const fold=mcEl("details","owner-group object-disclosure");
    fold.open=this._folds[key]===true||(this._folds[key]===undefined&&this._detailLevel!=="Basic"&&key.endsWith(":preferences"));
    fold.setAttribute("data-disclosure",key);
    fold.addEventListener("toggle",()=>{this._folds[key]=fold.open;});
    const summary=mcEl("summary","",mcTr(title));
    if(hint)summary.append(mcEl("span","owner-summary-count",hint));
    fold.append(summary,content);
    container.append(fold);
    return fold;
  }
  ownerDetails(container,scope,record,content){
    const key=scope+":"+record.id,open=this._open===key;
    const fold=mcEl("details","owner-group object-disclosure");
    fold.open=open;fold.setAttribute("data-disclosure",key+":settings");
    const summary=mcEl("summary","",mcTr(scope==="asset"?"Asset settings":"Charger settings"));
    summary.addEventListener("click",event=>{
      event?.preventDefault?.();
      if(!this.guardDraftNavigation()||this._unsavedInput)return;
      this._open=open?"":key;
      if(!open&&this._editingField.endsWith(":setup"))this._editingField="";
      this.render();
      const next=[...(this.shadowRoot?.querySelectorAll?.("details[data-disclosure]")||[])].find(node=>node.getAttribute("data-disclosure")===key+":settings");
      next?.querySelector("summary")?.focus();
    });
    fold.append(summary,content);container.append(fold);
  }
  ownerFacts(container,scope,record,primaryFields=[]){
    // Every accepted persisted field appears under the one owning Device.
    // Details are compact by default and fold independently by stable ID.
    const desired=this.savedConfig();
    record=(scope==="controller"?desired?.controller:
      desired?.[scope==="asset"?"assets":"chargers"]?.find(row=>row.id===record.id))||record;
    const groups=MC_OWNER_GROUPS[scope]||[];
    const wrapper=mcEl("section","owner-inventory");
    const covered=new Set(),readers=new Map();
    const revision=this.settingsRevision();
    const canDraft=this.canEditSettings();
    wrapper.setAttribute("data-owner-editor",scope+":"+record.id);
    const renderField=(parent,field)=>{
      const label=MC_OWNER_NAMES[field]||field.replace(/_/g," ");
      if(canDraft&&!primaryFields.includes(field)&&!["id","physical_commissioned","dedicated_asset_id"].includes(field)){
        const control=mcEl("div","owner-draft-field");
        control.setAttribute("data-owner-field",scope+":"+record.id+":"+field);
        if(["phase_limits_a","phase_ids","ready_by_weekdays","charging_windows","connected_states","disconnected_states"].includes(field))control.append(mcEl("p","muted small",mcTr(label)));
        const read=this.dashboardFieldControl(control,scope,record,field);
        const initial=JSON.stringify(read());
        readers.set(field,{read,initial});
        parent.append(control);return;
      }
      const line=mcEl("div","owner-field");
      const info=mcEl("div","owner-field-info");
      info.append(mcEl("div","owner-field-label",mcTr(label)),
        MC_EDIT_SOURCE_DOMAINS[field]&&record[field]?mcEntityReference(record[field]):
          mcEl("div","owner-field-value",mcOwnerReadValue(record[field],field,this._data?.timezone)));
      line.append(info);
      parent.append(line);
    };
    const fold=(title,fields,key)=>{
      const fieldsNode=mcEl("div","owner-fields");
      fields.forEach(field=>renderField(fieldsNode,field));
      if(this._folds[key]===undefined&&(this._detailLevel==="Expert"||groups[0]?.[0]===title||this._detailLevel==="Advanced"&&!/sources|hardware/i.test(title)))this._folds[key]=true;
      const summaryFields=scope==="controller"?
        ["name","mode","max_parallel","max_power_kw","power_adjustment_interval_minutes","plan_label_mode","plan_color_by","show_indicative_forecast"]:
        scope==="asset"?["kind","target_soc","requested_kwh","requested_duration_minutes","requested_budget_amount","ready_by","ready_by_repeat","capacity_kwh","max_charge_kw"]:
        ["kind","control_owner","rated_power_kw","phase_count","voltage_v"];
      const hints=fields.filter(field=>summaryFields.includes(field)&&record[field]!=null).slice(0,3).map(field=>
        field==="max_parallel"?record[field]+" "+mcTr("chargers"):
          field==="requested_budget_amount"?record[field]+" "+(record.requested_budget_currency||"EUR"):
          mcOwnerReadValue(record[field],field,this._data?.timezone));
      if(scope==="asset"&&title==="Price & charging decisions"){
        const cap=record.maximum_price_per_kwh;
        const defaults=this._data?.asset_policy_defaults||{};
        const value=field=>record[field]??defaults[field];
        hints.push(cap==null?mcTr("No price limit"):mcPlanRate(cap,record.price_currency)||mcTr("Unknown"));
        if(Number.isFinite(value("priority")))hints.push(mcTr(MC_OWNER_NAMES.priority)+" "+value("priority"));
        for(const field of ["continuous_charging","maintain_soc_until_ready_by"]){
          const enabled=value(field);
          if(typeof enabled==="boolean")hints.push(mcTr(MC_OWNER_NAMES[field])+": "+mcTr(enabled?"Yes":"No"));
        }
        for(const field of ["minimum_soc_pct","low_soc_trigger_pct","low_price_trigger_per_kwh"]){
          const trigger=record[field];
          if(Number.isFinite(trigger))hints.push(mcTr(MC_OWNER_NAMES[field])+" "+
            (field==="low_price_trigger_per_kwh"?mcPlanRate(trigger,record.price_currency)||mcTr("Unknown"):trigger+"%"));
        }
        const kind=value("opportunistic_kind");
        if(kind)hints.push(mcTr(MC_OWNER_NAMES.opportunistic_kind)+" "+mcTr(kind==="off"?"Off":kind)+
          (kind!=="off"&&Number.isFinite(record.opportunistic_level_pct)?" · "+record.opportunistic_level_pct+"%":""));
      }
      if(!hints.length&&fields.some(field=>MC_EDIT_SOURCE_DOMAINS[field]))
        hints.push(fields.filter(field=>MC_EDIT_SOURCE_DOMAINS[field]&&record[field]).length+" "+mcTr("configured fields"));
      const section=this.disclosure(wrapper,key,title,fieldsNode,hints.join(" · "));
      section.setAttribute("data-owner-group",key);
    };
    for(const [title,fields] of groups){
      fields.forEach(field=>covered.add(field));
      fold(title,fields,scope+":"+record.id+":"+title);
    }
    // A newly supported source key may never disappear during a version
    // upgrade just because the bundled frontend is older than the backend.
    const extra=Object.keys(record).filter(key=>!covered.has(key)&&!(scope==="charger"&&key==="physical_commissioned"));
    if(extra.length)fold("Additional owner settings",extra,
      scope+":"+record.id+":additional");
    if(canDraft){
      const actions=mcEl("div","dashboard-edit-actions owner-draft-actions");
      const submit=mcButton("Save",async()=>{
        if(revision!==this.settingsRevision()){
          this._settingsFeedback={status:"rejected",message:"Settings changed; refresh and retry"};
          this.showEditError(wrapper);return;
        }
        const changes={};
        try{for(const [field,{read,initial}] of readers){
          const value=read();if(JSON.stringify(value)!==initial)changes[field]=value;
        }}catch(error){this._settingsFeedback={status:"rejected",message:String(error.message)};this.showEditError(wrapper);return;}
        if(!Object.keys(changes).length)return;
        submit.disabled=true;
        const accepted=await this.saveSettings(scope,record.id,changes,"save",true,revision,wrapper);
        if(!accepted||this._settingsFeedback?.status==="rejected")submit.disabled=false;
      });
      submit.disabled=true;actions.hidden=true;
      const cancel=mcButton("Cancel",()=>{this._settingsFeedback=null;this.render();});
      const notice=mcEl("p","muted small");notice.setAttribute("role","status");
      const changed=()=>{
        let dirty=false,valid=true;
        for(const {read,initial} of readers.values()){
          try{if(JSON.stringify(read())!==initial)dirty=true;}
          catch(_error){dirty=true;valid=false;}
        }
        // Reverting every changed field is a no-op, not an unsaved edit.
        // Never clear a pending settings transaction just by changing a form.
        dirty=dirty||Boolean(this._pendingSettings)||Boolean(this._settingsBusy);
        this._unsavedInput=dirty;
        this._ownerDraftDirty=dirty?{wrapper,notice,revision}:null;
        actions.hidden=!dirty;
        if(!dirty)notice.textContent="";
        submit.disabled=!dirty||!valid||this._settingsBusy||Boolean(this._pendingSettings)||!this.canEditSettings();
      };
      this.liveUpdate(()=>{if(this._ownerDraftDirty?.wrapper===wrapper&&revision!==this.settingsRevision()){notice.textContent=mcTr("Settings changed; refresh and retry");}});
      // Listen to both text entry and native change on controls; no write
      // occurs before Save. Explicit Cancel rebuilds authoritative values.
      const bind=node=>{if(["INPUT","SELECT","TEXTAREA"].includes(node.tagName)){node.addEventListener("input",changed);node.addEventListener("change",changed);}for(const child of node.children||[])bind(child);};
      bind(wrapper);actions.append(submit,cancel);wrapper.append(notice,actions);
    }
    if(this._detailLevel==="Expert")wrapper.append(mcEl("p","muted small",
      mcTr("Read from Home Assistant configuration")+" · "+
      Object.keys(record).length+" "+mcTr("configured fields")+" · "+
      mcTr("Missing values are not assumed")));
    if(this.canEditSettings())this.dashboardDelete(wrapper,scope,record);
    container.append(wrapper);
  }
  // Visual mapping only: reuse native physical state and evidence, never
  // confuse managed activation, configured current or planned power with draw.
  compactOwner(charger,asset=null){
    const state=this._data.charger_states?.[charger?.id];
    const projection=asset?state?.asset_operational_status:state?.operational_status;
    const power=this._data.observations?.chargers?.[charger?.id]?.power_kw;
    const outcome=this._data.command_outcomes?.[charger?.id];
    if(projection?.status==="problem"||projection?.status==="charging"||state?.switch_state==="on"||this._data.active_sessions?.[charger?.id]||(power?.quality==="ok"&&power.value>0.05)||["rejected","execution_unknown","accepted_unconfirmed"].includes(outcome?.status))return false;
    if(asset&&(this._focusAsset===asset.id||this._goalEditor===asset.id||this._scheduleEditor===asset.id||this._assignmentEditor===asset.id||this._batteryEditor===asset.id))return false;
    const owner=(asset?"asset:":"charger:")+(asset?.id||charger?.id);
    if(this._open===owner||this._editingField.startsWith(owner+":"))return false;
    return !charger||state?.connection_state==="no_asset_connected"||projection?.status==="ready"||(!asset&&!charger.asset&&power?.quality==="ok"&&power.value===0);
  }
  operationalIndicator(charger,asset=null){
    const indicator=mcEl("span","operational-indicator");
    this.liveUpdate(()=>{
      const current=this.liveCharger(charger,asset?.id??null);
      const state=this._data.charger_states?.[current?.id];
      const projection=asset?state?.asset_operational_status:state?.operational_status;
      const tone=projection?.status||(current?"unknown":charger?"unknown":"idle");
      const control=this._data.command_capabilities?.[current?.id]?.control_mode;
      const idleLabel=!current?(charger?"Unknown":"Not assigned"):
        state?.connection_state==="no_asset_connected"?(asset?"Vehicle not connected":"Disconnected"):
        state?.connection_state==="unknown"?"Connection unknown":
        projection?.reason==="ENABLED_WAITING_FOR_VEHICLE"?"Waiting for vehicle":
        state?.charging_session==="stopped"||state?.charging_session==="paused"?"Not charging":"Idle";
      const power=this._data.observations?.chargers?.[current?.id]?.power_kw;
      const knownZero=power?.quality==="ok"&&Number.isFinite(power.value)&&power.value<=0.05;
      const label=({problem:"Problem",charging:"Charging",ready:knownZero?"Ready":"Unknown",idle:knownZero&&idleLabel==="Idle"?"Not charging":idleLabel}[tone]||"Unknown");
      indicator.className="operational-indicator "+(tone==="ready"?"idle":tone);
      if(label==="Connection unknown"||label==="Unknown")indicator.className="operational-indicator unknown";
      indicator.setAttribute("data-control-mode",current?.control_owner!=="external"?control||"":"");
      indicator.setAttribute("data-operational-status",tone);
      const explanation=tone==="problem"?(projection?.reason?mcReason(projection.reason):mcTr("Connection unknown")):"";
      indicator.textContent=mcTr(label)+(explanation?" · "+explanation:"");
      indicator.setAttribute("title",explanation||mcTr(label));
      indicator.setAttribute("aria-label",mcTr(label)+(explanation?" · "+explanation:""));
    });
    return indicator;
  }
  controlLabel(card,charger,assetId=null){
    if(!charger)return;
    const node=mcEl("p","control-label muted small");card.append(node);
    this.liveUpdate(()=>{
      const current=this.liveCharger(charger,assetId);
      const capability=this._data.command_capabilities?.[current?.id];
      const mode=this._data.configuration?.controller?.mode;
      const auto=capability?.automation_enabled;
      const label=!current?mcTr("Unknown"):current.control_owner==="external"?mcTr("External control (monitor only)"):
        auto===true?mcTr("Automatic enabled")+(mode&&mode!=="Automatic"?" · "+mcTr(mode):""):
        auto===false?mcTr("Automatic paused"):mcTr(capability?.control_mode||"Unknown");
      node.textContent=label+(capability?.resident_manual_active?" · "+mcTr("Manual charging"):"");
    });
  }
  actualPower(card,charger,assetId=null){
    if(!charger)return;
    const row=mcEl("div","row charger-power");
    const value=mcEl("strong","value");
    const attribution=mcEl("span","muted small");
    const powerLabel=assetId===null?"Actual power":"Actual charger power";
    row.append(mcIconLabel(mcEl("span","muted small",powerLabel),powerLabel,mcIconFor("Actual power")),value,attribution);
    card.append(row);
    this.liveUpdate(()=>{
      const current=this.liveCharger(charger,assetId);
      const power=this._data.observations?.chargers?.[current?.id]?.power_kw;
      value.textContent=mcPowerValue(power);
      value.setAttribute("title",power?.quality==="ok"?"":mcReason(power?.reason));
      const attributed=this._data.observations?.assets?.[assetId]?.effective_power_kw;
      attribution.hidden=assetId===null||power?.quality!=="ok"||!(power.value>0)||attributed?.quality==="ok";
      attribution.textContent=attribution.hidden?"":mcTr("Effective charging power")+" · "+mcTr("Unknown");
    });
  }
  vehicleSummary(card,asset,charger,showConnection=true){
    const d=this._tab==="Charging Plan"&&this._planPerspective?{...this._data,plan_view_dimension:this._planPerspective}:this._data,obs=d.observations?.assets?.[asset.id]||{};
    const chargerState=d.charger_states?.[charger?.id];
    const connection=charger?mcTr(chargerState?.connection_state==="asset_connected"?"Connected":
      chargerState?.connection_state==="no_asset_connected"?"Vehicle not connected":"Connection unknown"):mcTr("Not assigned");
    const activation=chargerState?.activation==="inactive"?mcTr("Inactive"):"";
    const color=mcPlanOwnerColor(d,asset.id,charger?.id);
    const summary=mcEl("div","vehicle-summary");
    const row=mcEl("div","row");
    const goal=mcEl("div","vehicle-target");
    const finite=["requested_kwh","requested_duration_minutes","requested_budget_amount"].some(key=>asset[key]!=null);
    if(finite)goal.append(mcEl("strong","vehicle-soc",mcAssetGoalText(asset)));
    else if(!charger&&asset.target_soc==null&&obs.soc?.quality!=="ok")goal.append(mcEl("span","muted small",mcTr("No charging goal")));
    else goal.append(mcEl("strong","vehicle-soc",mcSocText(obs.soc)),
      mcEl("span","muted small"," → "+mcAssetGoalText(asset)));
    const state=mcEl("div","vehicle-state muted small");
    const connectionLabel=mcEl("div","",connection+(activation?" · "+activation:""));
    this.liveUpdate(()=>{
      const current=this.liveCharger(charger,asset.id),observed=this._data.charger_states?.[current?.id];
      connectionLabel.textContent=mcTr(!current?(charger?"Unknown":"Not assigned"):observed?.connection_state==="asset_connected"?"Connected":observed?.connection_state==="no_asset_connected"?"Vehicle not connected":"Connection unknown")+(observed?.activation==="inactive"?" · "+mcTr("Inactive"):"");
    });
    state.append(connectionLabel,
      mcEl("div","",charger?.name||mcTr("No charger assigned")));
    row.append(goal);if(showConnection)row.append(state);summary.append(row);
    if(!finite){
      const battery=mcEl("div"),warning=mcEl("div","small pending");summary.append(battery,warning);
      this.liveUpdate(()=>{
        const current=this._data.observations?.assets?.[asset.id]?.soc;
        battery.replaceChildren();mcSocBar(battery,current,color);
        const value=goal.children[0];if(value?.className==="vehicle-soc")value.textContent=mcSocText(current);
        warning.hidden=current?.quality==="ok"||(!asset.soc_entity&&asset.target_soc==null);
        const stale=current?.quality==="stale",lastAt=current?.last_value_at;
        warning.textContent=warning.hidden?"":stale?mcTr("Data not up to date")+(lastAt?" · "+mcTime(lastAt,this._data.timezone):""):mcTr("Battery level unavailable");
        warning.title=warning.hidden?"":[asset.soc_entity,lastAt?mcTime(lastAt,this._data.timezone):null].filter(Boolean).join(" · ");
      });
    }
    const schedule=mcEl("div","row vehicle-deadline");
    const frequency=mcEl("strong"),deadline=mcEl("span");schedule.append(frequency,deadline);
    this.liveUpdate(()=>{
      const current=this._data.configuration?.assets?.find(row=>row.id===asset.id);
      const observed=this._data.observations?.assets?.[asset.id];
      const next=observed?.next_ready_by!==undefined?observed.next_ready_by:current?.ready_by;
      frequency.textContent=mcTr(current?.ready_by_repeat==="daily"?"Daily":["weekly","specific_days"].includes(current?.ready_by_repeat)?"Specific days":next?"Once":"No deadline");
      deadline.textContent=next?mcTr("Ready By")+" · "+mcTime(next,this._data.timezone):"";
    });
    summary.append(schedule);card.append(summary);
    return state;
  }
  goalTimeline(container,goal,color){
    const windows=goal.timeline_windows||[];
    const start=Date.parse(this._data.start),end=Date.parse(this._data.end);
    const deadline=Date.parse(goal.deadline);
    if(!Number.isFinite(start)||!Number.isFinite(end)||end<=start)return;
    const pos=value=>Math.max(0,Math.min(100,100*(value-start)/(end-start)));
    const block=mcEl("div","goal-timeline");
    block.setAttribute("aria-label",mcTr(goal.conditional?"Indicative charging plan":"Charging plan"));
    block.setAttribute("data-range-start",String(start));block.setAttribute("data-range-end",String(end));
    block.append(mcEl("div","muted small",mcTr(goal.conditional?"Indicative charging plan":"Charging plan")));
    const track=mcEl("div","goal-track");
    for(const item of windows){
      const a=Date.parse(item.start),b=Date.parse(item.end);
      if(!Number.isFinite(a)||!Number.isFinite(b)||b<=a||b<=start||a>=end)continue;
      const slot=mcEl("span","goal-window"+(goal.conditional?" conditional":""));
      slot.style.left=pos(a)+"%";slot.style.width=(pos(b)-pos(a))+"%";
      slot.style.background=color;slot.title=mcTime(item.start,this._data.timezone)+" – "+mcTime(item.end,this._data.timezone);
      track.append(slot);
    }
    if(Number.isFinite(deadline)&&deadline>=start&&deadline<=end){
      const marker=mcEl("span","goal-deadline-marker");
      marker.style.left=pos(deadline)+"%";marker.title=mcTr("Ready By")+" "+mcTime(goal.deadline,this._data.timezone);
      marker.setAttribute("aria-label",marker.title);track.append(marker);
    }
    block.append(track);
    const labels=mcEl("div","row goal-ticks muted small");
    for(const t of [start,start+(end-start)/4,start+(end-start)/2,start+(end-start)*3/4,end]){
      const tick=mcEl("span","",mcPlanTickText(t,this._data));
      tick.style.left=pos(t)+"%";
      tick.style.transform=t===start?"none":t===end?"translateX(-100%)":"translateX(-50%)";
      labels.append(tick);
    }
    block.append(labels);
    container.append(block);
  }
  goalAssessment(card,asset,charger){
    // The Asset owns daily intent even when the Controller has no qualified
    // assessment. Never use another Asset's result or hide its own actions.
    if(!charger)return false;
    const assessment=this._data?.goal_assessments?.[charger.id];
    const goal=assessment?.asset_id===asset.id?assessment:null;
    const foldKey="goal:"+asset.id+":"+charger.id;
    const result=mcEl("div","goal-outcome");
    const evidence=mcEl("div","goal-evidence");
    const foldBody=mcEl("div","configuration-rows");
    foldBody.append(evidence);
    const fold=this.disclosure(result,foldKey,"Planning details",foldBody);
    const summary=fold.children[0];
    const headline=mcEl("strong","goal-status");
    const compact=mcEl("span","goal-summary-values muted small");
    const timeline=mcEl("div");
    summary.replaceChildren(headline,compact);
    // The accessible name follows the visible outcome and its values.
    if(this._tab==="Charging Plan")result.append(timeline);
    else evidence.append(timeline);
    const labels={target_met:"Goal reached",achievable:"Goal achievable by deadline",
      planned:"Goal planned",shortfall:"Goal not covered by current plan",
      cannot_assess:"Cannot assess goal"};
    const assumptions={IF_ACTIVATED:"If activated",IF_CONNECTED_NOW:"If connected now",
      IF_SELECTED_VEHICLE_CONFIRMED:"If selected vehicle is confirmed",
      IF_LAST_SOC_CONFIRMED:"Data not up to date",
      IF_CAPABILITY_VERIFIED:"If charger capability is verified",
      USER_EXPECTED_CONNECTION_TIME:"Expected connection"};
    const priceFields=["maximum_price_per_kwh","opportunistic_kind","opportunistic_level_pct","price_currency"];
    const assetEdit=this._editingField.startsWith("asset:"+asset.id+":")&&this._editingOrigin===foldKey;
    const controllerEdit=this._editingField.startsWith("controller:")&&this._editingOrigin===foldKey;
    const editing=assetEdit||controllerEdit||this._goalEditor===asset.id||
      this._scheduleEditor===asset.id||this._batteryEditor===asset.id;
    if(editing){fold.open=true;this._folds[foldKey]=true;}
    const sourceAsset=this.savedConfig()?.assets?.find(row=>row.id===asset.id)||asset;
    const controller=this.savedConfig()?.controller||this._data.configuration?.controller;
    const reason=goal?.reason;
    const missingSoc=["SOC_SOURCE_UNAVAILABLE","SOC_PRIORITY_SOURCE_UNAVAILABLE"].includes(reason);
    const missingPrice=["PRICE_UNAVAILABLE","PRICE_SOURCE_UNAVAILABLE","BUDGET_EFFECTIVE_TARIFF_UNAVAILABLE"].includes(reason);
    if(this.canEditSettings()){
      const controls=mcEl("div","configuration-rows");
      if(reason==="PRICE_LIMIT_BLOCKED"||(assetEdit&&priceFields.some(field=>this._editingField==="asset:"+asset.id+":"+field))){
        for(const field of priceFields)
          this.contextualField(controls,"asset",sourceAsset,field,MC_OWNER_NAMES[field]||field,"",foldKey);
      }
      if(missingSoc||(assetEdit&&this._editingField==="asset:"+asset.id+":soc_entity"))
        this.contextualField(controls,"asset",sourceAsset,"soc_entity",MC_OWNER_NAMES.soc_entity,"",foldKey);
      if(controller&&(missingPrice||controllerEdit&&["price_entity","current_price_entity"].some(field=>this._editingField==="controller:"+controller.id+":"+field))){
        for(const field of ["price_entity","current_price_entity"])
          this.contextualField(controls,"controller",controller,field,MC_OWNER_NAMES[field],"",foldKey);
      }
      if(controller&&(reason==="SOLAR_UNAVAILABLE"||controllerEdit&&this._editingField==="controller:"+controller.id+":mode"))
        this.contextualField(controls,"controller",controller,"mode",MC_OWNER_NAMES.mode,"",foldKey);
      // Daily actions stay visible; the same owner editor opens inside the
      // existing planning disclosure, never a second configuration surface.
      const planning=mcEl("div","topic-actions planning-controls");
      this.assetPlanControls(planning,controls,asset);result.append(planning);
      if(controls.children.length)foldBody.append(controls);
    }else{
      const controls=mcEl("div","configuration-rows"),planning=mcEl("div","topic-actions planning-controls");
      this.assetPlanControls(planning,controls,asset);
      if(planning.children.length)result.append(planning);
      if(controls.children.length)foldBody.append(controls);
      if(missingSoc&&sourceAsset.soc_entity)
        mcPair(foldBody,mcTr(MC_OWNER_NAMES.soc_entity),mcEntityReference(sourceAsset.soc_entity));
    }
    const tariffDetails=mcEl("div");foldBody.append(tariffDetails);
    const socGoal=asset.target_soc!==undefined&&
      ["requested_kwh","requested_duration_minutes","requested_budget_amount"].every(k=>asset[k]==null);
    if(socGoal&&goal?.status!=="target_met"&&
      (asset.capacity_kwh==null||asset.charge_efficiency==null)){
      const missing=[asset.capacity_kwh==null?"Battery capacity":null,
        asset.charge_efficiency==null?"Charging efficiency":null].filter(Boolean);
      foldBody.append(mcEl("p","plan-caution",missing.map(mcTr).join(" · ")));
      if(this.canEditSettings()){
        if(this._batteryEditor===asset.id)this.batteryEditor(foldBody,asset);
        else foldBody.append(mcButton(mcTr("Complete battery data"),()=>{
          if(this._unsavedInput)return;
          this._batteryEditor=asset.id;this._folds[foldKey]=true;this.render();
        }));
      }
    }
    // One live read-only presentation of the backend's assessment. Keep
    // mutable editor DOM separate so native refresh cannot discard a draft.
    let previous=null;
    this.liveUpdate(()=>{
      const current=this._data.goal_assessments?.[charger.id];
      const valid=current?.asset_id===asset.id;
      if(!valid){
        result.setAttribute("data-goal-status","unavailable");
        headline.className="goal-status pending";
        headline.textContent=mcTr("Cannot assess goal");
        compact.textContent=mcTr("Unknown");
        evidence.hidden=true;timeline.hidden=true;tariffDetails.hidden=true;
        previous=null;
        return;
      }
      evidence.hidden=false;timeline.hidden=false;tariffDetails.hidden=false;
      result.setAttribute("data-goal-status",current.status);
      const cap=mcPlanRate(current.effective_price_cap,current.price_currency);
      const configured=mcPlanRate(current.configured_price_cap,current.price_currency);
      const positive=current.status==="target_met"||(current.status==="achievable"&&!current.conditional);
      const waitingForConnection=current.conditional&&["IF_CONNECTED_NOW","USER_EXPECTED_CONNECTION_TIME"].includes(current.assumption)&&
        this._data.charger_states?.[charger.id]?.connection_state==="no_asset_connected";
      const caution=["shortfall","cannot_assess"].includes(current.status)||(current.conditional&&current.status!=="target_met"&&!waitingForConnection);
      const priceBlocked=current.reason==="PRICE_LIMIT_BLOCKED"&&cap;
      const label=(current.conditional&&current.status!=="target_met"?mcTr("Indicative")+" · ":"")+
        (priceBlocked?mcTr("Goal not covered at max.")+" "+cap:waitingForConnection&&current.status==="achievable"?
          mcTr("Goal achievable if connected in time"):mcTr(labels[current.status]||"Cannot assess goal"));
      headline.className="goal-status "+(positive?"confirmed":caution?"pending":"");
      mcIconLabel(headline,label,positive?"check-circle-outline":caution?"alert-circle-outline":"clock-outline",positive?"good":caution?"warn":"quiet");
      const summaryParts=[];
      if(current.reason&&current.reason!=="PROPOSED"&&current.reason!=="TARGET_MET"&&!priceBlocked)
        summaryParts.push(mcReason(current.reason));
      const first=current.timeline_windows?.[0];
      if(first?.start&&first.end)
        summaryParts.push(mcTime(first.start,this._data.timezone)+" – "+mcTime(first.end,this._data.timezone));
      else if(current.next_charge_at)
        summaryParts.push(mcTr("Next charge")+" "+mcTime(current.next_charge_at,this._data.timezone));
      if(current.status!=="target_met"&&Number.isFinite(current.planned_grid_kwh)&&Number.isFinite(current.required_grid_kwh))
        summaryParts.push(current.planned_grid_kwh.toFixed(2)+" / "+current.required_grid_kwh.toFixed(2)+" kWh");
      if(current.deadline)summaryParts.push(mcTr("Ready By")+" "+mcTime(current.deadline,this._data.timezone));
      if(current.conditional&&current.status!=="target_met")
        summaryParts.push(mcTr("Not reserved"));
      compact.textContent=summaryParts.join(" · ");
      const tariff=this._data.observations?.sources||{};
      const signature=JSON.stringify([current,tariff.tariff_source,tariff.tariff_basis,tariff.tariff_quality]);
      if(signature===previous)return;
      previous=signature;evidence.replaceChildren();timeline.replaceChildren();tariffDetails.replaceChildren();
      if(tariff.tariff_source)mcPair(tariffDetails,mcTr("Forecast source"),mcEntityReference(tariff.tariff_source));
      if(tariff.tariff_basis)mcPair(tariffDetails,mcTr("Forecast price basis"),mcPriceBasis(tariff.tariff_basis));
      if(tariff.tariff_quality)mcPair(tariffDetails,mcTr("Tariff"),mcReason(tariff.tariff_quality));
      const metrics=mcEl("div","goal-metrics");
      for(const [field,caption] of [["required_grid_kwh","Required"],["planned_grid_kwh","Planned"],["shortfall_grid_kwh","Shortfall"]]){
        const cell=mcEl("div","goal-metric");
        cell.append(mcEl("span","muted small",mcTr(caption)),
          mcEl("strong","",Number.isFinite(current[field])?current[field].toFixed(2)+" kWh":mcTr("Unknown")));
        metrics.append(cell);
      }
      evidence.append(metrics);
      const planningLabels={economy:"Economy",solar:"Solar",negative_tariff:"Negative tariff",
        ready_by_fallback:"Ready By",deadline_recovery:"Deadline recovery"};
      if(current.planning_mode)mcPair(evidence,mcTr("Charging mode"),mcTr(current.planning_mode));
      if(current.planning_strategy)mcPair(evidence,mcTr("Charging strategy"),
        current.planning_strategy.split(",").map(key=>mcTr(planningLabels[key]||key)).join(" · "));
      if(current.deadline)mcPair(evidence,mcTr("Ready By"),mcTime(current.deadline,this._data.timezone));
      if(current.planned_finish_at)mcPair(evidence,mcTr("Planned finish"),mcTime(current.planned_finish_at,this._data.timezone));
      if(configured)mcPair(evidence,mcTr("Maximum price per kWh"),configured);
      if(cap&&cap!==configured)mcPair(evidence,mcTr("Effective maximum price"),cap);
      if(current.reason&&current.reason!=="PROPOSED"&&current.reason!=="TARGET_MET")
        mcPair(evidence,mcTr("Reason"),mcReason(current.reason));
      if(current.conditional&&current.status!=="target_met")
        evidence.append(mcEl("p","muted small",(assumptions[current.assumption]?mcTr(assumptions[current.assumption])+" · ":"")+mcTr("Not reserved")));
      if(current.status!=="target_met"){
        const minimum=current.minimum_planning_power_kw;
        if(Number.isFinite(minimum))mcPair(evidence,mcTr(current.minimum_planning_power_assumed?
          "Assumed minimum planning power":"Minimum planning power"),minimum.toFixed(2)+" kW");
        if(Number.isFinite(current.maximum_reserved_power_kw))mcPair(evidence,mcTr("Maximum reserved power"),current.maximum_reserved_power_kw.toFixed(2)+" kW");
        if(Number.isFinite(current.session_draw_estimate?.power_kw))mcPair(evidence,
          mcTr("Forecast from measured session power"),current.session_draw_estimate.power_kw.toFixed(2)+" kW");
        if(current.headroom_boost)evidence.append(mcEl("p","muted small",mcTr("Conservative plan · available boost")));
        if(current.deadline_recovery)evidence.append(mcEl("p","muted small",mcTr("Deadline recovery · higher verified setpoint, actual draw may differ")));
      }
      if((current.timeline_windows||[]).length&&
          (!current.conditional||this._data.configuration?.controller?.show_indicative_forecast!==false)){
        const d=this._tab==="Charging Plan"&&this._planPerspective?{...this._data,plan_view_dimension:this._planPerspective}:this._data;
        this.goalTimeline(timeline,current,mcPlanOwnerColor(d,asset.id,charger.id));
      }
      if(this._tab!=="Charging Plan")evidence.append(timeline);
    });
    card.append(result);return true;
  }
  batteryEditor(container,asset){
    const draft=this._batteryDrafts[asset.id]||{
      capacity:asset.capacity_kwh??"",efficiency:asset.charge_efficiency==null?"":asset.charge_efficiency*100,
      revision:this.settingsRevision()
    };
    const form=mcEl("div","goal-controls");
    const capacity=this.field(form,mcTr("Usable battery capacity (kWh)"),draft.capacity,"number");
    const efficiency=this.field(form,mcTr("Charging efficiency (%)"),draft.efficiency,"number");
    capacity.setAttribute("min","0.01");capacity.setAttribute("step","0.01");
    efficiency.setAttribute("min","0.01");efficiency.setAttribute("max","100");efficiency.setAttribute("step","0.1");
    const remember=()=>{this._batteryDrafts[asset.id]={capacity:capacity.value,efficiency:efficiency.value,revision:draft.revision};this._unsavedInput=true;};
    capacity.addEventListener("input",remember);efficiency.addEventListener("input",remember);
    container.append(form,mcEl("p","muted small",mcTr("Use the vehicle's usable battery capacity and your charging efficiency estimate. No value is assumed.")));
    const actions=mcEl("div","controls");
    const save=mcButton(mcTr("Save battery data"),async()=>{
      remember();
      const kwh=Number(capacity.value),pct=Number(efficiency.value);
      if(!capacity.value.trim()||!efficiency.value.trim()||!Number.isFinite(kwh)||kwh<=0||!Number.isFinite(pct)||pct<=0||pct>100){
        this._settingsFeedback={status:"rejected",message:"Enter a positive capacity and efficiency between 0 and 100%"};this.showEditError(container);return;
      }
      const accepted=await this.saveSettings("asset",asset.id,{capacity_kwh:kwh,charge_efficiency:pct/100},"save",false,draft.revision,container);
      if(accepted&&this._settingsFeedback?.status==="confirmed"){
        delete this._batteryDrafts[asset.id];this._batteryEditor="";this.render();
      }
    });
    save.disabled=this._settingsBusy;
    actions.append(save,mcButton(mcTr("Cancel"),()=>{delete this._batteryDrafts[asset.id];this._batteryEditor="";this.render();}));
    container.append(actions);
  }
  assetGoalEditor(card,asset){
    const kind=asset.requested_budget_amount!==undefined?"budget":
      asset.requested_duration_minutes!==undefined?"duration":
      asset.requested_kwh!==undefined?"energy":"soc";
    const original=kind==="budget"?asset.requested_budget_amount:
      kind==="duration"?asset.requested_duration_minutes:
      kind==="energy"?asset.requested_kwh:asset.target_soc;
    const stored=this._goalDrafts[asset.id];
    const draft=stored||{mode:kind,value:original===undefined?"":String(original),revision:this.settingsRevision()};
    if(!this.canEditDailyAsset(asset.id,"goal"))return;
    const form=mcEl("section","quick-goal");
    form.append(mcEl("h4","",mcTr("Set charging goal")));
    const controls=mcEl("div","goal-controls");
    const goal=this.field(controls,mcTr("I want to charge to"),
      draft.mode,null,[
        ["soc",mcTr("Battery target (%)")],
        ["energy",mcTr("Extra energy (kWh)")],
        ["duration",mcTr("Charging time (minutes)")],
        ["budget",mcTr("Charging budget (€)")]
      ]);
    const amount=this.field(controls,mcTr("Amount"),draft.value,"number");
    amount.setAttribute("min",draft.mode==="soc"?"0":"0.01");
    amount.setAttribute("step",draft.mode==="duration"?"1":"0.01");
    goal.disabled=this._settingsBusy;
    amount.disabled=this._settingsBusy;
    goal.addEventListener("change",()=>{
      this._goalDrafts[asset.id]={mode:goal.value,value:"",revision:draft.revision};
      this.render();
    });
    amount.addEventListener("input",()=>{
      this._goalDrafts[asset.id]={mode:goal.value,value:amount.value,revision:draft.revision};
    });
    const action=mcButton(mcTr("Save charging goal"),()=>{
      const number=Number(amount.value);
      if(!amount.value.trim()||!Number.isFinite(number)||
          number<0||(goal.value!=="soc"&&number<=0)||
          (goal.value==="soc"&&number>100)||
          (goal.value==="duration"&&!Number.isInteger(number))||
          (goal.value==="budget"&&number>10000)){
        this._settingsFeedback={status:"rejected",message:"Invalid charging amount"};
        this.render();return;
      }
      const changes={
        requested_kwh:null,requested_duration_minutes:null,
        requested_budget_amount:null,requested_budget_currency:null
      };
      if(goal.value==="soc")changes.target_soc=number;
      if(goal.value==="energy")changes.requested_kwh=number;
      if(goal.value==="duration")changes.requested_duration_minutes=number;
      if(goal.value==="budget"){
        changes.requested_budget_amount=number;
        changes.requested_budget_currency="EUR";
      }
      void (async()=>{
        const accepted=await this.saveSettings("asset",asset.id,changes,"save",false,draft.revision,form);
        if(accepted&&this._settingsFeedback?.status==="confirmed"){
          delete this._goalDrafts[asset.id];this._goalEditor="";this.render();
        }
      })();
    });
    action.disabled=this._settingsBusy;
    form.append(controls,action,mcButton(mcTr("Cancel"),()=>{
      delete this._goalDrafts[asset.id];this._goalEditor="";this.render();
    }));
    if(draft.mode==="budget")form.append(mcEl("p","muted small",
      mcTr("Indicative energy budget, not a guaranteed electricity bill")));
    card.append(form);
  }
  assetPlanControls(actions,editorTarget,asset){
    const canGoal=this.canEditDailyAsset(asset.id,"goal"),canSchedule=this.canEditDailyAsset(asset.id,"schedule");
    if(!canGoal&&!canSchedule)return;
    const toggle=kind=>{
      if(this._unsavedInput||this._settingsBusy||this._pendingSettings)return;
      this._goalEditor=kind==="goal"&&this._goalEditor!==asset.id?asset.id:"";
      this._scheduleEditor=kind==="schedule"&&this._scheduleEditor!==asset.id?asset.id:"";
      this._assignmentEditor="";this._manualEditor="";this._batteryEditor="";this._editingField="";this._editingOrigin="";
      this.render();
    };
    const goal=mcButton("Set charging goal",()=>toggle("goal"));
    const schedule=mcButton(this._scheduleEditor===asset.id?"Hide charging schedule":"Schedule charging",()=>toggle("schedule"));
    goal.disabled=this._settingsBusy;schedule.disabled=this._settingsBusy;
    if(canGoal)actions.append(goal);
    if(canSchedule)actions.append(schedule);
    if(canGoal&&this._goalEditor===asset.id)this.assetGoalEditor(editorTarget,asset);
    if(canSchedule&&this._scheduleEditor===asset.id){
      const schedulePanel=mcEl("div","details schedule-editor");
      schedulePanel.append(mcEl("h4","",mcTr("When should the vehicle be ready?")));
      this.nativeRepeatEditor(schedulePanel,asset);editorTarget.append(schedulePanel);
    }
  }
  assetDailyActions(card,a,charger,chargers,showPlan,assignment,assessed=false){
    const block=mcEl("div","topic-quick");
    const controls=mcEl("div","topic-actions charge-controls");
    if(charger)this.chargingQuickActions(controls,charger,a.id);
    if(controls.children.length)block.append(controls);
    const planning=mcEl("div","topic-actions planning-controls");
    const editors=mcEl("div");
    if(!assessed)this.assetPlanControls(planning,editors,a);
    if(planning.children.length)block.append(planning);
    card.append(block);
    this.assetChargerAssignment(card,a,charger,chargers,assignment||block);
    if(showPlan){
      const plan=mcEl("div","topic-actions plan-link");
      plan.append(mcButton("Charging plan",()=>{
        this._manualEditor="";this._tab="Charging Plan";this.selectViewRange(this._day,"asset:"+a.id);
      }));
      card.append(plan);
    }
    if(charger){this.manualChargingPanel(card,charger,a.id);this.chargingCommandFeedback(card,charger,a.id);}
    if(editors.children.length)card.append(editors);
  }
  chargingQuickActions(controls,charger,assetId=null){
    if(!["manual_start","manual_stop","auto"].some(action=>this.canCharge(charger.id,action)))return;
    const actions=[["Start charging","manual_start"],["Stop charging","manual_stop"],["Auto","auto"]];
    const buttons=actions.map(([label,action])=>{
      const button=mcButton(label,()=>{
        if(button.disabled||!this.liveCharger(charger,assetId)||!this.canCharge(charger.id,action))return;
        const cap=this._data.command_capabilities?.[charger.id]||{};
        if(action==="manual_start"&&cap.resident_default_reason!=="READY"){
          if(cap.resident_start_allowed===true)this.openChargingOptions(charger.id);
          return;
        }
        this.command(charger.id,action);
      });
      button.setAttribute("data-mc-live-command",action);controls.append(button);return button;
    });
    this.liveUpdate(()=>{
      const current=this.liveCharger(charger,assetId),capability=this._data.command_capabilities?.[charger.id]||{};
      const unavailable=!current||current.control_owner==="external";
      const reason=capability.resident_default_reason||"SOURCE_NOT_SELECTED";
      const [start,stop,auto]=buttons;
      start.disabled=unavailable||!this.canCharge(charger.id,"manual_start")||!this.nativeCommandEntity(charger.id,"manual_start")||this.commandBusy(charger.id,"manual_start")||(reason!=="READY"&&capability.resident_start_allowed!==true)||Boolean(this._data.active_sessions?.[charger.id]);
      const disconnected=this._data.charger_states?.[charger.id]?.connection_state==="no_asset_connected";
      start.title=start.disabled?(disconnected&&reason==="PHYSICAL_CONNECTION_UNVERIFIED"?mcTr("Vehicle not connected"):mcReason(reason)):"";
      stop.disabled=unavailable||!this.canCharge(charger.id,"manual_stop")||!this.nativeCommandEntity(charger.id,"manual_stop")||this.commandBusy(charger.id,"manual_stop")||!(capability.stop_request_allowed??capability.stop_allowed);
      stop.title=capability.stop_allowed?"":mcReason(capability.control_source_reason||"NATIVE_SWITCH_UNAVAILABLE");
      auto.disabled=unavailable||!this.canCharge(charger.id,"auto")||!this.nativeCommandEntity(charger.id,"auto")||this.commandBusy(charger.id,"auto")||capability.auto_allowed!==true||
        (capability.automation_enabled===true&&!capability.resident_manual_active)||capability.control_mode==="Automatic"&&!capability.resident_manual_active;
      const active=Boolean(this._data.active_sessions?.[charger.id])||this._data.charger_states?.[charger.id]?.operational_status?.status==="charging";
      start.setAttribute("data-primary-action",String(!active&&!start.disabled));
      stop.setAttribute("data-primary-action",String(active&&!stop.disabled));
      const alternativeReady = capability.resident_start_allowed === true && reason !== "READY" && !unavailable;
      auto.setAttribute("data-primary-action",String(!active&&start.disabled&&!auto.disabled&&!alternativeReady));
    });
  }
  chargingCommandFeedback(card,charger,assetId=null){
    const status=mcEl("p","small command-feedback");card.append(status);
    this.liveUpdate(()=>{
      const local=this._commandFeedback[charger.id],remote=this._data.command_outcomes?.[charger.id];
      const outcome=local&&["requested","accepted_unconfirmed","rejected","execution_unknown"].includes(local.status)?local:remote||local;
      const bad=["rejected","execution_unknown"].includes(outcome?.status);
      const pending=["requested","accepted_unconfirmed"].includes(outcome?.status);
      const changed=!this.liveCharger(charger,assetId);
      const cap=this._data.command_capabilities?.[charger.id]||{};
      const recovery=cap.recovery_required===true;
      status.hidden=!bad&&!pending&&!changed&&!recovery;
      status.className="small command-feedback"+(bad||changed?" error":pending||recovery?" pending":"");
      status.textContent=changed?mcTr("Settings changed; refresh and retry"):recovery?mcReason("PREVIOUS_COMMAND_UNCONFIRMED"):bad?mcReason(outcome.reason):pending?mcTr("Pending"):"";
      status.setAttribute("role",bad||changed?"alert":"status");
    });
  }
  openChargingOptions(chargerId){
    if(!this.guardDraftNavigation())return;
    this._manualEditor=chargerId;
    this._goalEditor="";this._scheduleEditor="";this._assignmentEditor="";this.render();
  }
  manualChargingPanel(card,charger,assetId=null){
    const d=this._data,capability=d.command_capabilities?.[charger.id]||{},session=d.active_sessions?.[charger.id];
    const adjusting=Boolean(session?.resident_override);
    const summary=mcEl("div","manual-summary");card.append(summary);
    this.liveUpdate(()=>{
      const freshSession=this._data.active_sessions?.[charger.id];
      const freshCap=this._data.command_capabilities?.[charger.id]||{};
      summary.hidden=!this.liveCharger(charger,assetId)||!freshSession?.resident_override||(assetId!==null&&freshSession.asset_id!==assetId);
      summary.replaceChildren();
      if(summary.hidden)return;
      summary.append(mcEl("strong","",mcTr("Manual session active")));
      if(freshSession.switch_only)summary.append(mcEl("p","muted small",mcTr("Switch on · charging not measured")));
      const goal=freshSession.requested_duration_minutes!=null?freshSession.requested_duration_minutes+" min":freshSession.requested_kwh!=null?freshSession.requested_kwh+" kWh":freshSession.requested_budget_amount!=null?freshSession.requested_budget_amount+" "+freshSession.requested_budget_currency:freshSession.soc_target!=null?freshSession.soc_target+"%":mcTr("Unknown");
      mcPair(summary,mcTr("Charging goal"),goal);
      mcPair(summary,mcTr("Session ends no later than"),mcTime(freshSession.hard_stop_at,this._data.timezone));
      const remaining=freshCap.resident_remaining;
      if(remaining){
        if(Number.isFinite(remaining.minutes))mcPair(summary,"Remaining time",remaining.minutes+" min");
        if(Number.isFinite(remaining.energy_kwh))mcPair(summary,"Remaining energy",remaining.energy_kwh+" kWh");
        if(Number.isFinite(remaining.budget))mcPair(summary,"Remaining budget",remaining.budget+" "+freshSession.requested_budget_currency);
      }
      if(freshSession.target_current_a!=null){
        const setup=this._data.charger_setup?.[charger.id]?.effective_electrical||charger;
        const kw=freshSession.target_current_a*Number(setup.voltage_v)*Number(setup.phase_count)/1000;
        mcPair(summary,mcTr("Session power limit (kW)"),Number.isFinite(kw)&&kw>0?kw.toFixed(2)+" kW":freshSession.target_current_a+" A");
      }
    });
    if((!session||adjusting)&&this.canCharge(charger.id,adjusting?"manual_adjust":"manual_start")&&charger.control_owner!=="external"){
      // Explicit optional pre-start intent remains available; ordinary Start
      // uses the backend-owned default without a form.
      const options=mcButton(adjusting?"Adjust charging":"Charging options",()=>{
        if(this._manualEditor!==charger.id){this.openChargingOptions(charger.id);return;}
        if(!this.guardDraftNavigation())return;
        this._manualEditor="";this.render();
      });
      options.setAttribute("aria-expanded",String(this._manualEditor===charger.id));
      options.setAttribute("data-mc-charging-options","");
      const note=mcEl("p","muted small");card.append(options,note);
      this.liveUpdate(()=>{
        const fresh=this._data.command_capabilities?.[charger.id]||{},active=this._data.active_sessions?.[charger.id];
        const current=this.liveCharger(charger,assetId);
        options.disabled=!current||!this.canCharge(charger.id,adjusting?"manual_adjust":"manual_start")||current.control_owner==="external"||Boolean(active?.resident_override)!==adjusting||Boolean(active&&!active.resident_override)||this.commandBusy(charger.id,adjusting?"manual_adjust":"manual_start")||(adjusting&&!fresh.resident_adjust_allowed);
        // A qualified alternative is an invitation to choose a goal, not
        // permission to silently replace the backend's default START intent.
        const alternativeReady = !adjusting && !active && !options.disabled &&
          fresh.resident_start_allowed === true && fresh.resident_default_reason !== "READY";
        options.setAttribute("data-primary-action","false");
        const disconnected=this._data.charger_states?.[charger.id]?.connection_state==="no_asset_connected"&&fresh.resident_default_reason==="PHYSICAL_CONNECTION_UNVERIFIED";
        note.hidden=Boolean(active)||!fresh.resident_default_reason||fresh.resident_default_reason==="READY"||alternativeReady;
        note.textContent=note.hidden?"":disconnected?mcTr("Waiting for vehicle"):mcTr("Start unavailable")+" · "+mcReason(fresh.resident_default_reason);
      });
    }
    if((session&&!adjusting)||this._manualEditor!==charger.id||!this.canCharge(charger.id,adjusting?"manual_adjust":"manual_start")||charger.control_owner==="external")return;
    card.className+=" expanded";
    const editor=mcEl("section","manual-editor quick-goal");
    editor.append(mcEl("h4","",mcTr(adjusting?"Adjust charging":"Manual charging")),
      mcEl("p","muted small",mcTr("Manual charging overrides the local strategy; safety limits remain active.")));
    const reasons=(adjusting?capability.resident_adjust_goal_reasons:capability.resident_goal_reasons)||{};
    const choices=[...(adjusting?[["keep",mcTr("Keep current goal")]]:[]),...(charger.asset?[["goal",mcTr("Until charging goal")]]:[]),["duration",mcTr("Time limit")],["energy",mcTr("Energy limit (kWh)")],["budget",mcTr("Budget limit (€)")]];
    const first=adjusting?"keep":choices.find(([key])=>reasons[key]==="READY")?.[0]||choices[0][0];
    const durationDefault=String(capability.resident_duration_default_minutes??"");
    const draft=this._manualDrafts[charger.id]||{kind:first,duration:String(session?.requested_duration_minutes??durationDefault),durationUnit:"minutes",energy:String(session?.requested_kwh??""),budget:String(session?.requested_budget_amount??""),power:"",sessionStartedAt:session?.started_at};
    this._manualDrafts[charger.id]=draft;
    const choice=this.field(editor,mcTr("Charging goal"),draft.kind,null,choices);
    choice.addEventListener("change",()=>{draft.kind=choice.value;this.render();});
    const fields=mcEl("div","goal-controls");
    let amount=null;
    if(draft.kind==="duration"){
      const unit=this.field(fields,"Duration unit",draft.durationUnit,null,[["minutes",mcTr("minutes")],["hours",mcTr("hours")]]);
      unit.addEventListener("change",()=>{draft.durationUnit=unit.value;draft.duration=unit.value==="hours"?String(Number(durationDefault)/60):durationDefault;this.render();});
    }
    if(!["goal","keep"].includes(draft.kind)){
      amount=this.field(fields,draft.kind==="duration"?(draft.durationUnit==="hours"?"Time limit (hours)":"Time limit (minutes)"):draft.kind==="energy"?"Energy limit (kWh)":"Budget limit (€)",draft[draft.kind],"number");
      amount.addEventListener("input",()=>{draft[draft.kind]=amount.value;update();});
    }
    const setup=d.charger_setup?.[charger.id],electrical=setup?.effective_electrical||charger;
    const grid=setup?.effective_current||charger;
    const factor=Number(electrical.voltage_v)*Number(electrical.phase_count)/1000;
    const adjustable=charger.kind==="variable_current"&&factor>0&&grid.min_current_a>0&&grid.current_step_a>0&&grid.max_current_a>=grid.min_current_a;
    if(adjustable){
      const power=this.field(fields,"Session power limit (kW)",draft.power,"number");
      power.setAttribute("placeholder",adjusting&&Number.isFinite(session.target_current_a)?(session.target_current_a*factor).toFixed(2)+" kW · "+mcTr("Keep current power"):mcTr("Highest safe power"));power.setAttribute("step","any");
      power.addEventListener("input",()=>{draft.power=power.value;update();});
    }
    editor.append(fields);
    const payload=()=>{
      let request=adjusting?{session_started_at:draft.sessionStartedAt}:{};
      if(adjusting&&draft.kind==="goal")request.use_asset_goal=true;
      if(!["goal","keep"].includes(draft.kind)){
        const n=Number(draft[draft.kind]),minutes=n*(draft.durationUnit==="hours"?60:1);
        if(!(n>0&&Number.isFinite(n)))return null;
        if(draft.kind==="duration"){if(!Number.isInteger(minutes)||minutes>1440)return null;request.duration_minutes=minutes;}
        else if(draft.kind==="energy"){if(n>1000)return null;request.energy_kwh=n;}
        else {if(n>10000)return null;request.cost_amount=n;request.currency="EUR";}
      }
      if(adjustable&&draft.power.trim()){
        const cap=Number(draft.power);
        if(!Number.isFinite(cap)||cap<grid.min_current_a*factor)return null;
        const limit=Math.min(grid.max_current_a,cap/factor);
        request.current_a=Number((grid.min_current_a+Math.floor((limit-grid.min_current_a)/grid.current_step_a+1e-9)*grid.current_step_a).toFixed(6));
      }
      return request;
    };
    const live=()=>this._data?.command_capabilities?.[charger.id]||{};
    const reason=()=>adjusting?(live().resident_adjust_goal_reasons?.[draft.kind]||"SOURCE_NOT_SELECTED"):(live().resident_goal_reasons?.[draft.kind]||live().manual_one_off_reason||"SOURCE_NOT_SELECTED");
    const sameOwner=()=>this._data?.configuration?.chargers?.some(c=>c.id===charger.id&&c.asset===charger.asset&&c.control_owner!=="external");
    const action=adjusting?"manual_adjust":"manual_start";
    const sameSession=()=>!adjusting||this._data?.active_sessions?.[charger.id]?.started_at===draft.sessionStartedAt;
    const allowed=()=>this.canCharge(charger.id,action)&&Boolean(this.nativeCommandEntity(charger.id,action)&&this._data?.configuration_revision)&&sameOwner()&&sameSession()&&(adjusting?live().resident_adjust_allowed===true:live().resident_start_allowed===true)&&reason()==="READY"&&!this.commandBusy(charger.id,action);
    const submit=mcButton(adjusting?"Apply charging adjustment":"Start manual charging",()=>{const req=payload();if(req&&allowed())this.command(charger.id,action,req);});
    const feedback=mcEl("p","muted small");
    const update=()=>{submit.disabled=!allowed()||payload()===null;feedback.textContent=!sameOwner()||!sameSession()?mcTr("Configuration changed; reopen manual charging"):reason()==="READY"?"":mcReason(reason());};
    this._manualRefresh=update;
    const row=mcEl("div","topic-actions");row.append(submit,mcButton("Cancel",()=>{this._manualEditor="";delete this._manualDrafts[charger.id];this.render();}));
    editor.append(feedback,row);update();card.append(editor);
  }
  assetChargerAssignment(card,a,charger,chargers,actions=card){
  if(this.canEditSettings()&&chargers.length){
    const change=mcButton(
      mcTr(charger?"Change charger":"Assign charger"),()=>{
        this._assignmentEditor=this._assignmentEditor===a.id?"":a.id;
        this._goalEditor="";this._scheduleEditor="";this._manualEditor="";this.render();
      }
    );
    change.disabled=this._settingsBusy;
    actions.append(change);
    if(this._assignmentEditor===a.id){
      // A selected Vehicle belongs to exactly one Charger Config Entry
      // field. Do not silently replace a different assigned Vehicle.
      const candidates=chargers.filter(c=>!c.asset||c.asset===a.id);
      const editor=mcEl("div","details assignment-editor");
      const revision=this.settingsRevision();
      editor.append(mcEl("p","muted small",
        mcTr("Changes are applied when safe")));
      if(candidates.length){
        const chooser=mcEl("select");
        chooser.setAttribute("aria-label",mcTr("Select charger"));
        for(const candidate of candidates){
          const option=mcEl("option","",candidate.name);
          option.value=candidate.id;
          chooser.append(option);
        }
        chooser.value=charger?.id||candidates[0].id;
        const apply=mcButton(mcTr("Assign selected charger"),()=>{
          if(!chooser.value||chooser.value===charger?.id)return;
          this.saveSettings("charger",chooser.value,{asset:a.id},"save",false,revision,editor);
        });
        apply.disabled=this._settingsBusy||
          !chooser.value||chooser.value===charger?.id;
        chooser.addEventListener("change",()=>{
          apply.disabled=this._settingsBusy||
            !chooser.value||chooser.value===charger?.id;
        });
        editor.append(chooser,apply);
      }else editor.append(mcEl("p","muted small","No free charger"));
      if(charger){
        const detach=mcButton(mcTr("Unassign charger"),()=>
          this.saveSettings("charger",charger.id,{asset:null},"save",false,revision,editor));
        detach.disabled=this._settingsBusy;
        editor.append(detach);
      }
      editor.append(mcButton(mcTr("Close assignment"),()=>{
        this._assignmentEditor="";this.render();
      }));
      card.append(editor);
    }
  }
  }
  activeSessionDetails(container,charger,assetId=null){
    // Keep this read-only region live independently of an open owner editor.
    // No controls are recreated and another asset's session is never shown.
    const host=mcEl("div");
    host.setAttribute("data-session-progress",charger.id);
    container.append(host);
    let previous=null;
    this.liveUpdate(()=>{
      const current=this._data.configuration?.chargers;
      const assigned=assetId===null||!Array.isArray(current)||
        current.some(row=>row.id===charger.id&&row.asset===assetId);
      const session=this._data.active_sessions?.[charger.id];
      const financial=this._data.session_costs?.charger?.[charger.id]?.active;
      const eligible=assigned&&session&&(assetId===null||session.asset_id===assetId);
      const signature=eligible?JSON.stringify([session,financial,this._data.timezone]):"";
      if(signature===previous)return;
      previous=signature;
      host.hidden=!eligible;
      if(!eligible){host.replaceChildren();return;}
      const panel=mcEl("div");
      mcPair(panel,"Start",mcTime(session.started_at,this._data.timezone));
      // Reuse the matching background financial snapshot while the bounded
      // history request is pending; never use another session's priced kWh.
      const portion=financial?.started_at===session.started_at&&financial?.asset_id===session.asset_id?
        financial.observed_portion:null;
      const matching=financial?.started_at===session.started_at&&financial?.asset_id===session.asset_id;
      const evidence={...session};
      if(portion&&(!session.observed_portion||
        String(portion.as_of)>String(session.observed_portion.as_of)))evidence.observed_portion=portion;
      if(matching&&financial.power_coverage&&(!session.power_coverage||
        String(financial.power_coverage.as_of)>String(session.power_coverage.as_of))){
        for(const key of ["power_coverage","observed_draw_minutes","draw_duration_quality","elapsed_minutes"])
          if(financial[key]!==undefined)evidence[key]=financial[key];
      }
      this.sessionMetrics(panel,evidence,false,true);
      if(!session.resident_override){
        const goal=session.requested_budget_amount!=null?session.requested_budget_amount+" "+session.requested_budget_currency:
          session.requested_kwh!=null?session.requested_kwh+" kWh":session.requested_duration_minutes!=null?
          session.requested_duration_minutes+" "+mcTr("minutes"):session.soc_target!=null?session.soc_target+"%":mcTr("Not set");
        mcPair(panel,"Active session goal",goal);
      }
      if(session.requested_budget_amount!=null){
        mcPair(panel,"Indicative budget used",Number.isFinite(session.budget_cost)?session.budget_cost+" "+session.requested_budget_currency:mcTr("Unknown"));
        mcPair(panel,"Budget measurement quality",mcReason(session.budget_quality||"unknown"));
      }
      const live=mcEl("section","session-summary active-session");
      live.setAttribute("data-active-session",charger.id);
      live.append(mcEl("strong","",mcTr("Active session")),panel);
      host.replaceChildren(live);
    });
  }
  assetCard(a,chargers,overview){
    const d=this._data;
    const card=mcEl("div","card object-card topic-card");card.setAttribute("data-mc-object","asset:"+a.id);const folds=mcEl("div");const charger=chargers.find(x=>x.asset===a.id);
    const obs=((d.observations||{}).assets||{})[a.id]||{};
    const header=mcEl("div","row");header.append(mcIconLabel(mcEl("h3","",a.name),a.name,mcAssetIcon(a)),this.operationalIndicator(charger,a));
    if(this._open==="asset:"+a.id||this._goalEditor===a.id||this._scheduleEditor===a.id||
        this._assignmentEditor===a.id||this._batteryEditor===a.id||this._editingField.startsWith("asset:"+a.id+":"))card.className+=" expanded";
    card.append(header);
    this.controlLabel(card,charger,a.id);
    const assignment=this.vehicleSummary(card,a,charger);
    const assessed=this.goalAssessment(card,a,charger);
    if(a.temporary)card.append(mcEl("p","small",mcTr("Guest")+" · "+mcTime(a.expires_at,d.timezone)));
    this.actualPower(card,charger,a.id);
    this.financialSummary(card,"asset",a.id,folds);
    this.assetDailyActions(card,a,charger,chargers,overview,assignment,assessed);
    if(charger){
      this.activeSessionDetails(card,charger,a.id);
      if(overview)this.observedChargerActivity(card,charger,a.id);
    }
    card.append(...Array.from(folds.children));
    return {card,charger,obs};
  }
  assets(container){
    const d=this._data,assets=d.configuration.assets||[],chargers=d.configuration.chargers||[];
    this.title(container,mcTr("Chargeable Assets")+" ("+assets.length+")");
    this.feedback(container);
    if(!assets.length)this.notice(container,"No vehicles",false);
    if(this.canEditSettings()&&this._assetEditor!=="new")container.append(mcButton("Add asset",()=>{
      this._assetEditor="new";this.render();
    }));
    this.assetCreate(container);
    const assetCards=mcEl("div","object-grid");container.append(assetCards);
    const arranged=this._focusAsset?
      [...assets].sort((a,b)=>(a.id===this._focusAsset?-1:0)-
                            (b.id===this._focusAsset?-1:0)):
      assets;
    if(this._focusAsset){
      const selected=assets.find(row=>row.id===this._focusAsset);
      if(selected)container.append(mcEl("p","small",
        mcTr("Selected vehicle")+" · "+selected.name));
    }
    for(const a of arranged){
      const {card,charger,obs}=this.assetCard(a,chargers,false);
      const detail=mcEl("div","details");
      if(this._open==="asset:"+a.id){
        if(charger&&a.requested_budget_amount!==undefined){
          const current=(d.active_sessions||{})[charger.id];
          if(current?.budget_quality==="qualified_effective_meter_increments"||
             current?.budget_quality==="conservative_effective_upper_bound"){
            const conservative=current.budget_quality==="conservative_effective_upper_bound";
            mcPair(detail,mcTr(conservative?"Conservative budget upper bound":
              "Indicative variable spending"),
              Number(current.budget_cost||0).toFixed(2)+" "+
              (current.requested_budget_currency||"EUR"));
            mcPair(detail,mcTr(conservative?"Budget remaining (conservative)":
              "Budget remaining"),
              Math.max(0,a.requested_budget_amount-(current.budget_cost||0)).toFixed(2)+
              " "+(current.requested_budget_currency||"EUR"));
          }else if(current?.requested_budget_amount!=null)
            mcPair(detail,mcTr("Budget progress"),mcTr("Unavailable"));
        }
        this.ownerFacts(detail,"asset",a);
      }
      this.ownerDetails(card,"asset",a,detail);
      if(this.compactOwner(charger,a))card.className+=" compact-owner";
      assetCards.append(card);
    }
  }
  assetCreate(container){
    const d=this._data;
    if(this.canEditSettings()&&this._assetEditor==="new"){
      const form=mcEl("form","card dashboard-create");form.append(mcEl("h3","","Add a chargeable asset"));
      const revision=this.settingsRevision();
      const name=this.field(form,"Asset name","","text");
      const kind=this.field(form,"Asset type","car",null,[
        ["car",mcTr("Car")],["bicycle",mcTr("Bicycle")],
        ["motorcycle",mcTr("Motorcycle")],["scooter",mcTr("Scooter")],
        ["other",mcTr("Other")]
      ]);
      const goal=this.field(form,mcTr("Charging goal"),"soc",null,[
        ["soc",mcTr("Battery target (%)")],["energy",mcTr("Energy (kWh)")],
        ["duration",mcTr("Duration (minutes)")],["budget",mcTr("Budget (€)")],
        ["none",mcTr("Set later")]
      ]);
      const amount=this.field(form,mcTr("Charging amount"),"80","number");
      form.append(mcEl("p","muted small","New permanent cars: Daily · 06:00 (local time)."));
      const battery=mcEl("div","owner-fields");
      const source=this.dashboardFieldControl(battery,"asset",{id:"new_asset"},"soc_entity");
      const health=mcEl("details","owner-group");
      health.append(mcEl("summary","",mcTr("Advanced")));
      const freshness=this.dashboardFieldControl(health,"asset",{id:"new_asset"},"soc_stale_entity");
      const capacity=this.field(battery,mcTr("Usable battery capacity (kWh)"),"","number");
      const efficiency=this.field(battery,mcTr("Charging efficiency (%)"),"","number");
      capacity.setAttribute("min","0.01");capacity.setAttribute("step","0.01");
      efficiency.setAttribute("min","0.01");efficiency.setAttribute("max","100");efficiency.setAttribute("step","0.1");
      battery.append(health);form.append(battery);
      const showBattery=()=>{battery.style.display=goal.value==="soc"?"":"none";};
      kind.addEventListener("change",()=>{goal.value=kind.value==="car"?"soc":"none";amount.value=kind.value==="car"?"80":"";showBattery();});
      goal.addEventListener("change",()=>{amount.value=goal.value==="soc"?"80":"";showBattery();});
      showBattery();
      const free=(d.configuration.chargers||[]).filter(ch=>!ch.asset);
      const assigned=this.field(form,mcTr("Select free charger (optional)"),
        "none",null,[["none",mcTr("Assign later")],
                    ...free.map(ch=>[ch.id,ch.name])]);
      const temporary=this.field(form,"Temporary guest","no",null,
        [["yes","Yes — temporary guest"],["no","No — permanent asset"]]);
      const guestDetails=mcEl("div");guestDetails.style.display="none";form.append(guestDetails);
      const expiry=this.field(guestDetails,mcTr("Guest for"),"24",null,[
        ["4",mcTr("4 hours")],["24",mcTr("24 hours")],
        ["48",mcTr("48 hours")],["168",mcTr("7 days")]
      ]);
      temporary.addEventListener("change",()=>{guestDetails.style.display=temporary.value==="yes"?"":"none";});
      form.append(mcButton("Create asset",()=>{
        const id=mcNewOwnerId(name.value,d.configuration.assets||[],"asset");
        const changes={name:name.value.trim(),kind:kind.value};
        if(assigned.value!=="none")
          changes.assign_charger_id=assigned.value;
        const requested=amount.value.trim();
        if(goal.value!=="none"&&requested){
          const value=Number(requested);
          if(!Number.isFinite(value)||value<0||
              (goal.value!=="soc"&&value===0)||(goal.value==="soc"&&value>100)||
              goal.value==="duration"&&!Number.isInteger(value)){
            this._settingsFeedback={status:"rejected",message:"Invalid charging amount"};
            this.showEditError(form);return;
          }
          if(goal.value==="soc")changes.target_soc=value;
          if(goal.value==="energy")changes.requested_kwh=value;
          if(goal.value==="duration")changes.requested_duration_minutes=value;
          if(goal.value==="budget"){
            changes.requested_budget_amount=value;
            changes.requested_budget_currency="EUR";
          }
        }
        if(goal.value==="soc"){
          const batteryCapacity=capacity.value.trim(),batteryEfficiency=efficiency.value.trim();
          if((batteryCapacity&&(!Number.isFinite(Number(batteryCapacity))||Number(batteryCapacity)<=0))||
             (batteryEfficiency&&(!Number.isFinite(Number(batteryEfficiency))||Number(batteryEfficiency)<=0||Number(batteryEfficiency)>100))){
            this._settingsFeedback={status:"rejected",message:"Invalid battery capacity or charging efficiency"};
            this.showEditError(form);return;
          }
          if(source())changes.soc_entity=source();
          if(source()&&freshness())changes.soc_stale_entity=freshness();
          if(batteryCapacity)changes.capacity_kwh=Number(batteryCapacity);
          if(batteryEfficiency)changes.charge_efficiency=Number(batteryEfficiency)/100;
        }
        if(temporary.value==="yes"){
          changes.temporary=true;
          // Relative expiry is a real absolute UTC instant; browser local
          // timezone cannot silently reinterpret a household wall clock.
          changes.expires_at=new Date(Date.now()+Number(expiry.value)*3600000).toISOString();
        }
        this.saveSettings("asset",id,changes,"create",false,revision,form);
      }));
      form.append(mcButton(mcTr("Cancel"),()=>{this._assetEditor="";this.render();}));
      container.append(form);
    }
  }
  dashboardChargerCreate(container){
    if(!this.canEditSettings())return;
    const box=mcEl("section","card dashboard-create");
    const revision=this.settingsRevision();
    box.append(mcEl("h3","",mcTr("Add charger")+" · "+
      mcTr("configured entirely in MultiCharge")));
    box.append(mcEl("p","muted small",
      "Active allows MultiCharge control. Inactive retains monitoring. Save sends no charging command."));
    const name=this.field(box,mcTr("Charger name"),"","text");
    const kind=this.field(box,mcTr("Control type"),"on_off",null,[
      ["on_off",mcTr("On/off")],["variable_current",mcTr("Variable current")]
    ]);
    const owner=this.field(box,mcTr("Activation"),"multicharge",null,[
      ["external",mcTr("Inactive")],["multicharge",mcTr("Active")]
    ]);
    const readSwitch=this.dashboardFieldControl(box,"charger",{id:"new_charger"},"control_entity");
    const power=this.field(box,mcTr("Rated power (kW)"),"","number");
    power.setAttribute("step","any");
    const tech=mcEl("details","owner-group");
    tech.append(mcEl("summary","",mcTr("Native connection, power and current sources")));
    const panel=mcEl("div","owner-fields");
    const advanced=mcEl("details","owner-group"),advancedPanel=mcEl("div","owner-fields");
    advanced.append(mcEl("summary","",mcTr("Advanced")),advancedPanel);
    const id=this.field(advancedPanel,mcTr("Stable charger ID"),"","text");
    const draft={id:"new_charger"};
    const readers={};
    const common=mcEl("div","owner-fields");
    for(const field of ["connected_entity","power_entity","energy_entity"])
      readers[field]=this.dashboardFieldControl(common,"charger",draft,field);
    const electrical=mcEl("div","owner-fields");
    for(const field of ["current_control_entity","current_readback_entity","phase_count","phase_ids","voltage_v"])
      readers[field]=this.dashboardFieldControl(electrical,"charger",draft,field);
    for(const field of ["connected_states","disconnected_states","session_entity",
      "min_current_a","max_current_a","current_step_a","fixed_current_a","circuit_id","circuit_limit_a"])
      readers[field]=this.dashboardFieldControl(advancedPanel,"charger",draft,field);
    panel.append(electrical,advanced);tech.append(panel);
    // The existing native discovery supplies draft suggestions on selection.
    // Save is the only approval/write; user-entered values are never overwritten.
    const discovery=mcEl("div","small muted");
    let selection="",generation=0,suggested={};
    const applySuggestions=proposals=>{
      let count=0;
      for(const [field,value] of Object.entries(proposals||{})){
        if(readers[field]?.setValue&&readers[field]()===null){
          readers[field].setValue(value);suggested[field]=value;count++;
        }
      }
      return count;
    };
    const refreshDiscovery=async()=>{
      const control=readSwitch(),selectedKind=kind.value;
      const key=JSON.stringify([control,selectedKind]),request=++generation;
      if(selection!==key){
        for(const [field,value] of Object.entries(suggested))
          if(readers[field]()===value)readers[field].setValue(null);
        suggested={};selection=key;
      }
      if(selectedKind==="variable_current")tech.open=true;
      if(!control){
        if(selectedKind==="variable_current")applySuggestions(this._data?.nominal_setup_defaults);
        discovery.textContent="";discover.disabled=false;return;
      }
      discover.disabled=true;
      try{
        const response=await this._hass.callWS({type:"robotix_multicharge/get_plan",
          day:this._day,include_history:false,discover_charger:{control_entity:control,kind:selectedKind}});
        if(request!==generation)return;
        const setup=response.charger_setup_draft;
        if(!setup)throw Error("Native discovery unavailable");
        const count=applySuggestions(setup.proposed_missing);
        discovery.textContent=setup.device_matched?count+" suggested fields populated. Review before Save.":
          "No native device match. Select the source entities manually.";
      }catch(error){if(request===generation)discovery.textContent=String(error?.message||"Native discovery unavailable");}
      finally{if(request===generation)discover.disabled=false;}
    };
    const discover=mcButton("Discover native sources",refreshDiscovery);
    readSwitch.onChange(refreshDiscovery);
    kind.addEventListener("change",refreshDiscovery);
    box.append(discover,discovery,common,tech);
    const actions=mcEl("div","dashboard-edit-actions");
    const save=mcButton(mcTr("Add charger"),async()=>{
      const uid=id.value.trim()||mcNewOwnerId(name.value,this._data.configuration.chargers||[],"charger");
      const rated=Number(power.value);
      if(!uid||!name.value.trim()||!Number.isFinite(rated)||rated<=0){
        this._settingsFeedback={status:"rejected",
          message:"Enter a charger name and rated power in kW"};
        this.showEditError(box);return;
      }
      const changes={name:name.value.trim(),kind:kind.value,rated_power_kw:rated};
      changes.control_owner=owner.value;
      const control=readSwitch();if(control)changes.control_entity=control;
      try{
        for(const [key,read] of Object.entries(readers)){
          const value=read();if(value!==null)changes[key]=value;
        }
      }catch(error){
        this._settingsFeedback={status:"rejected",message:String(error.message)};
        this.showEditError(box);return;
      }
      await this.saveSettings("charger",uid,changes,"create",true,revision,box);
    });
    save.disabled=this._settingsBusy;
    actions.append(save,mcButton(mcTr("Cancel"),()=>{
      this._createCharger=false;this.render();
    }));
    box.append(actions);container.append(box);
  }
  planEconomicLine(container,row){
    const item=mcEl("div","finance-period-note small");
    const money=value=>mcCurrency(value,row.currency)??mcTr("Cost valuation unavailable");
    const label=mcTr("Modeled plan · energy cost");
    item.append(mcEl("strong","",label+" · "+money(row.estimated_cost)));
    const pieces=[mcTr("Not a bill or measured saving")];
    if(row.price_basis)pieces.push(mcPriceBasis(row.price_basis));
    if(row.all_goals_covered===false)pieces.push(mcTr("Partial coverage"));
    if(row.baseline_comparable&&Number.isFinite(row.estimated_saving))
      pieces.push(mcTr("Difference vs initial plan")+" "+money(row.estimated_saving));
    if(Number.isFinite(row.planned_runs))pieces.push(mcTr("Planned charging runs")+" "+row.planned_runs);
    if(row.continuing_owned_chargers>0)pieces.push(mcTr("Owned continuation retained")+" "+
      row.retained_owned_continuations+"/"+row.continuing_owned_chargers);
    item.append(mcEl("p","muted small",pieces.join(" · ")));
    container.append(item);
  }
  formatCost(row){
    const partial=row?.cost==null&&row?.covered_cost!=null;
    const value=partial?row.covered_cost:row?.cost;
    const formatted=mcCurrency(value,row?.currency)??mcTr("Unknown");
    const basis=MC_PRICE_BASIS_LABELS[row?.basis];
    return formatted+(partial?" · "+mcTr("Partial coverage"):"")+(basis?" · "+mcTr(basis):"")+
      (row?.basis&&row.basis!=="effective"?" · "+mcTr("reference price, not an invoice"):"");
  }
  financeEnergy(row){
    return Number.isFinite(row?.observed_energy_kwh)&&row.observed_seconds>0?
      row.observed_energy_kwh.toFixed(2)+" kWh":"—";
  }
  financeAmount(row){
    const value=row?.cost??row?.covered_cost;
    const formatted=mcCurrency(value,row?.currency);
    return formatted!==null?
      (row.basis!=="effective"?"≈ ":"")+formatted+(row.cost==null?" · "+mcTr("Partial coverage"):""):"—";
  }
  financeDate(value){
    const parsed=new Date(value);
    if(!Number.isFinite(parsed.getTime()))return "";
    const parts=Object.fromEntries(new Intl.DateTimeFormat("en-CA",{timeZone:this._data.timezone||"UTC",year:"numeric",month:"2-digit",day:"2-digit"}).formatToParts(parsed).map(p=>[p.type,p.value]));
    return parts.year+"-"+parts.month+"-"+parts.day;
  }
  financePeriodRow(container,label,row,onSelect=null,selected=false){
    const line=mcEl("div","finance-period-row");
    const heading=onSelect?mcButton(label,onSelect,selected?"active":""):mcEl("strong","",mcTr(label));
    if(onSelect)heading.setAttribute("aria-pressed",String(selected));
    line.append(heading,mcEl("span","",this.financeEnergy(row)),mcEl("strong","",this.financeAmount(row)));
    const note=mcEl("div","finance-period-note muted small");
    const pieces=[];
    if(Number.isFinite(row?.average_price_per_kwh)&&row.currency)
      pieces.push(mcTr("Average charging price")+" "+row.average_price_per_kwh.toFixed(4)+" "+row.currency+"/kWh");
    const detailed=!onSelect||selected||this._detailLevel==="Expert";
    if(detailed&&Number.isFinite(row?.covered_energy_kwh))pieces.push(mcTr("Priced energy")+" "+row.covered_energy_kwh.toFixed(2)+" kWh");
    if(detailed&&row?.days_expected>0)pieces.push(row.days_available+"/"+row.days_expected+" "+mcTr("Days checked"));
    if(this._detailLevel==="Expert"&&row?.days_expected>0&&Number.isInteger(row.days_with_observations))
      pieces.push(row.days_with_observations+"/"+row.days_expected+" "+mcTr("Days with measurements"));
    // Partial monetary coverage is already in financeAmount.
    if(row?.days_partial>0||row?.days_available<row?.days_expected||(row?.cost!=null&&row?.expected_seconds>row?.observed_seconds+0.001)||(row?.cost==null&&row?.covered_cost==null))pieces.push(mcTr("Partial coverage"));
    if(Number.isFinite(row?.unpriced_energy_kwh)&&row.unpriced_energy_kwh>0)pieces.push(mcTr("Unpriced energy")+" "+row.unpriced_energy_kwh.toFixed(2)+" kWh");
    if(detailed){
      const lifecycle=row?.monitoring_lifecycle;
      if(lifecycle?.missing_days_before_entry_creation>0)
        pieces.push(mcTr("Missing days before entry creation")+" "+lifecycle.missing_days_before_entry_creation);
      if(lifecycle?.missing_days_since_entry_creation>0)
        pieces.push(mcTr("Missing days since entry creation")+" "+lifecycle.missing_days_since_entry_creation);
      const scope=row?.confirmed_session_coverage;
      if(scope&&scope.quality!=="unknown"&&scope.expected_seconds>0){
        pieces.push(mcTr("Confirmed session coverage")+" "+
          (scope.observed_seconds/60).toFixed(1)+"/"+(scope.expected_seconds/60).toFixed(1)+" min"+
          (!scope.scope_complete?" · "+mcTr("Session scope incomplete"):""));
      }
      const reasons={HISTORY_DAYS_MISSING:"History days missing",ARCHIVE_SLICES_MISSING:"Archive slices missing",
        NO_MONITORED_INTERVAL:"No monitored interval",PHYSICAL_OBSERVATION_GAPS:"Missing measurements",
        TARIFF_COVERAGE_GAPS:"Missing tariffs",ASSET_ATTRIBUTION_UNRESOLVED:"Unresolved vehicle attribution"};
      for(const reason of row?.coverage_reasons||[])if(reasons[reason])pieces.push(mcTr(reasons[reason]));
    }
    if(row?.quality==="mixed_price_basis_or_currency")pieces.push(mcTr("Mixed price basis or currency"));
    if(row?.basis)pieces.push(mcPriceBasis(row.basis));
    note.textContent=pieces.join(" · ")||mcTr("Unknown");
    line.append(note);container.append(line);
  }
  async loadFinanceDay(view,day){
    this._folds["finance:sessions"]=true;
    const generation=(view.generation||0)+1;
    view.generation=generation;view.loading=true;view.error="";view.history=null;view.sessionDraft=null;
    this.render();
    try{
      const response=await this._hass.callWS({type:"robotix_multicharge/get_plan",history_date:day,include_history:true});
      if(view.generation!==generation)return;
      if(response.configuration_revision!==this._data?.configuration_revision)throw Error("Configuration changed; refresh and retry");
      view.history=response;
    }catch(error){
      if(view.generation===generation)view.error=String(error?.message||"History unavailable");
    }finally{
      if(view.generation===generation){view.loading=false;this.passiveRender();}
    }
  }
  financeSessions(container,view,kind,id,period,source=this._data){
    const d=this._data;
    const range=source.period_costs?.[kind]?.[id]?.[period]||source.period_costs?.controller?.site?.[period];
    const bounds=this.financeBounds(view.period);
    const min=source.finance_start||(range?this.financeDate(range.start):bounds[0]),max=source.finance_end||bounds[1];
    if(!min||!max)return;
    const day=view.day&&view.day>=min&&view.day<=max?view.day:max;
    const controls=mcEl("div","row finance-session-controls");
    const date=this.field(controls,"Session date",view.sessionDraft??day,"date");
    date.setAttribute("min",min);date.setAttribute("max",max);
    const stageDay=()=>{view.sessionDraft=date.value;};
    date.addEventListener("input",stageDay);date.addEventListener("change",stageDay);
    const load=mcButton(view.loading?"Loading":"Show sessions",()=>{
      if(date.value>=min&&date.value<=max){view.day=date.value;void this.loadFinanceDay(view,date.value);}
    });
    load.disabled=!!view.loading;controls.append(load);container.append(controls);
    if(view.error)container.append(mcEl("p","plan-caution",view.error));
    if(!view.history||view.day!==day)return;
    if(view.unattributed)container.append(mcEl("p","muted small",mcTr("Vehicle unknown")+" · "+mcTr("Sessions overlapping the selected date. Full session amounts may include other dates; do not sum as a period total.")));
    const history=view.history;
    if(history.configuration_revision!==d.configuration_revision){
      container.append(mcEl("p","plan-caution","Configuration changed; reload session details"));return;
    }
    const first=Date.parse(history.start),last=Date.parse(history.end);
    const group=view.group||"asset",owner=view.owner||"";
    const attributedAsset=(row,observed)=>row.financial?row.financial.asset_id:observed||row.ended_at&&row.physical_stop_confirmed!==true?null:row.asset_id;
    const matches=(row,observed)=>Date.parse(row.started_at)<last&&Date.parse(row.ended_at||history.snapshot_at)>first&&
      (kind==="controller"||kind==="asset"&&attributedAsset(row,observed)===id||kind==="charger"&&row.charger_id===id)&&
      (!view.unattributed||!attributedAsset(row,observed))&&
      (!owner||(group==="asset"?attributedAsset(row,observed)===owner:row.charger_id===owner));
    const rows=[...(history.completed_sessions||[]).filter(row=>matches(row,false)).map(row=>({row,observed:false})),
      ...(history.observed_sessions||[]).filter(row=>matches(row,true)).map(row=>({row,observed:true})),
      ...Object.entries(history.active_sessions||{}).map(([uid,row])=>({...row,charger_id:uid})).filter(row=>matches(row,false)).map(row=>({row,observed:false}))];
    rows.sort((a,b)=>String(b.row.started_at).localeCompare(String(a.row.started_at)));
    container.append(mcEl("p","muted small",mcTr("Sessions overlapping the selected date. Full session amounts may include other dates; do not sum as a period total.")));
    const dayFinance=history.day_finance;
    if(dayFinance&&!view.unattributed){
      const dimension=kind==="controller"&&owner?group:kind;
      const ownerId=kind==="controller"&&owner?owner:id;
      const total=dayFinance.groups?.[dimension]?.[ownerId]?.today;
      if(total)this.financePeriodRow(container,"Selected date · observed total",total);
      const remaining=dayFinance.session_reconciliation?.[dimension]?.[ownerId];
      if(remaining){
        const residual=mcEl("div","finance-group-row");
        residual.append(mcEl("span","",mcTr("Not allocated to a unique session")),mcEl("span","",Number.isFinite(remaining.energy_kwh)?remaining.energy_kwh.toFixed(3)+" kWh":"—"),mcEl("strong","",this.financeAmount(remaining)));
        container.append(residual);
      }
    }
    const raw=history.actual_history_quality;
    if(!["SESSION_HISTORY","QUARTERS_NOT_REQUESTED","MEASURED"].includes(raw))container.append(mcEl("p","plan-caution",mcTr("Raw session history coverage")+" · "+mcReason(raw)+" · "+mcTr("Period totals may remain available from retained statistics.")));
    if(!rows.length){container.append(mcEl("p","muted small","No retained session evidence for selected day"));return;}
    const name=(kind,uid)=>uid?(d.configuration[kind==="asset"?"assets":"chargers"]||[]).find(row=>row.id===uid)?.name||uid:mcTr("Vehicle unknown");
    for(const {row,observed} of rows){
      const detail=mcEl("div");
      mcPair(detail,"Charger",name("charger",row.charger_id));mcPair(detail,"Vehicle",name("asset",attributedAsset(row,observed)));
      if(row.asset_id&&attributedAsset(row,observed)!==row.asset_id)mcPair(detail,"Original recorded vehicle (unconfirmed)",name("asset",row.asset_id));
      mcPair(detail,"Start",mcTime(row.started_at,d.timezone));mcPair(detail,"End",row.ended_at?mcTime(row.ended_at,d.timezone):mcTr("Active"));
      this.sessionMetrics(detail,row,observed,Boolean(row.financial));
      if(!observed&&row.ended_at){
        mcPair(detail,"Physical STOP confirmed",row.physical_stop_confirmed===true?mcTr("Yes"):mcTr("Unknown"));
        if(row.charger_id)mcPair(detail,"Stable charger ID",row.charger_id);
        if(row.asset_id)mcPair(detail,"Asset ID",row.asset_id);
      }
      const valuation=row.financial;
      if(valuation){
        mcPair(detail,"Charging cost",this.formatCost(valuation));
        const priced=valuation.priced_energy_kwh===undefined?
          (valuation.covered_cost!=null?valuation.energy_kwh:null):valuation.priced_energy_kwh;
        mcPair(detail,"Priced energy",Number.isFinite(priced)?priced.toFixed(3)+" kWh":mcTr("Unknown"));
        mcPair(detail,"Average charging price",Number.isFinite(valuation.average_price_per_kwh)&&valuation.currency?valuation.average_price_per_kwh.toFixed(4)+" "+valuation.currency+"/kWh":mcTr("Unknown"));
        mcPair(detail,"Valuation quality",mcReason(valuation.quality));
        if(valuation.energy_comparison==="different_energy_basis")
          detail.append(mcEl("p","muted small",mcTr("Different energy bases; valuation does not replace meter evidence.")));
      }
      const contribution=kind==="asset"||kind==="controller"&&owner&&group==="asset"?row.asset_day_contribution:row.day_contribution;
      if(contribution)this.financePeriodRow(detail,"Contribution on selected date",contribution);
      else if(dayFinance)detail.append(mcEl("p","muted small",mcTr("No uniquely qualified contribution on selected date")));
      if(row.physical_stop_decision)mcPair(detail,"STOP decision",mcReason(row.physical_stop_decision));
      if(row.stop_reason)mcPair(detail,"STOP confirmation",mcReason(row.stop_reason));
      const key="finance:session:"+kind+":"+id+":"+row.charger_id+":"+row.started_at+":"+(row.ended_at||"active");
      this.disclosure(container,key,mcTime(row.started_at,d.timezone)+" · "+name("charger",row.charger_id)+" · "+name("asset",attributedAsset(row,observed)),detail);
    }
  }
  financeBounds(period){
    const view=this._financeView,d=this._data;
    if(period==="custom")return [view.rangeStart,view.rangeEnd];
    const today=this.financeDate(d.period_costs?.controller?.site?.today?.start||d.snapshot_at||new Date());
    const start=this.financeDate(d.period_costs?.controller?.site?.[period]?.start)||
      (period==="year"?today.slice(0,4)+"-01-01":period==="month"?today.slice(0,7)+"-01":today);
    return [start,today];
  }
  refreshFinancePeriod(){
    if(!this._data||this._detached||!this._hass)return;
    const view=this._financeView,[first,last]=this.financeBounds(view.period);
    if(!first||!last)return;
    const token={first,last,revision:this._data.configuration_revision,epoch:this._viewEpoch};
    view.rangeToken=token;view.range=null;view.rangeError="";view.rangeLoading=true;
    this.render();void this.readFinancePeriod(token);
  }
  async readFinancePeriod(token){
    // A single in-flight analytical read; only the newest requested scope
    // is retained. Group changes reuse the exact same backend snapshot.
    if(this._financeRangePending||this._detached)return;
    const view=this._financeView;
    this._financeRangePending=token;
    try{
      const response=await this._hass.callWS({type:"robotix_multicharge/get_plan",finance_start:token.first,finance_end:token.last});
      if(view.rangeToken!==token||this._detached||this._viewEpoch!==token.epoch)return;
      if(response.configuration_revision!==token.revision||this._data?.configuration_revision!==token.revision||
         response.finance_start!==token.first||response.finance_end!==token.last)
        throw Error("Configuration changed; refresh and retry");
      view.range=response;
    }catch(error){
      if(view.rangeToken===token)view.rangeError=String(error?.message||"History unavailable");
    }finally{
      this._financeRangePending=null;
      if(view.rangeToken===token){view.rangeLoading=false;if(this._tab==="Finance & Consumption")this.passiveRender();}
      else if(this._tab==="Finance & Consumption"&&view.rangeToken&&!this._detached)void this.readFinancePeriod(view.rangeToken);
    }
  }
  selectFinancePeriod(period,first=null,last=null){
    const view=this._financeView;
    view.period=period;
    view.customDraft=null;view.sessionDraft=null;
    if(first!==null)view.rangeStart=first;
    if(last!==null)view.rangeEnd=last;
    view.day="";view.history=null;view.error="";view.generation=(view.generation||0)+1;view.loading=false;
    view.range=null;view.rangeError="";
    this.refreshFinancePeriod();
  }
  financeChart(container,range,view){
    // Use the exact backend-owned period or hourly evidence. Rendering
    // must not integrate power, multiply tariffs, prorate or invent zero.
    const source=range.finance_hourly||range;
    const slices=source.finance_slices||[];
    const totals=source.period_costs||{};
    const bins=slices.map(slice=>{
      const site=totals.controller?.site?.[slice.key];
      const first=Date.parse(site?.start),last=Date.parse(site?.end);
      return {...slice,first,last,x:first+(last-first)/2};
    }).filter(row=>Number.isFinite(row.first)&&row.last>row.first);
    if(!bins.length)return;
    const d=this._data,c=d.configuration||{};
    const group=view.group;
    const dimension=group==="total"?"controller":group;
    const owners=totals[dimension]||{};
    const configured=c[group==="asset"?"assets":"chargers"]||[];
    const resolveOwner=uid=>{
      const color=dimension==="controller"?"#478ab8":mcOwnerColor(dimension,uid,c,d.plan_palette);
      return {id:uid,label:dimension==="controller"?mcTr("Site total"):
        mcFinanceOwnerName(uid,configured,Object.keys(owners)),
        color:color.startsWith("var(")?"#757d87":color,
        rows:bins.map(bin=>owners[uid]?.[bin.key])};
    };
    let displayed=view.unattributed?[]:
      (dimension==="controller"?["site"]:view.owner?[view.owner]:Object.keys(owners)).map(resolveOwner);
    if(dimension!=="controller"&&(!view.owner||view.unattributed)){
      const rows=bins.map(bin=>source.period_reconciliation?.[bin.key]?.[dimension]);
      if(view.unattributed||rows.some(row=>Number.isFinite(row?.energy_kwh)&&row.energy_kwh!==0||
          Number.isFinite(row?.covered_cost)&&row.covered_cost!==0)){
        displayed.push({id:"unreconciled",label:mcTr(dimension==="asset"?"Vehicle unknown / unreconciled":"Unreconciled"),
          color:"#757d87",residual:true,rows});
      }
    }
    const energy=(owner,row)=>owner.residual?(Number.isFinite(row?.energy_kwh)?row.energy_kwh:null):
      Number.isFinite(row?.observed_energy_kwh)&&row.observed_seconds>0?row.observed_energy_kwh:null;
    const amount=row=>Number.isFinite(row?.cost??row?.covered_cost)&&/^[A-Z]{3}$/.test(row?.currency||"")&&row.basis?
      row.cost??row.covered_cost:null;
    const energyPartial=(owner,row)=>owner.residual||row?.days_partial>0||
      row?.days_available<row?.days_expected||row?.observed_seconds+0.001<row?.expected_seconds||
      (dimension==="asset"&&row?.unattributed_energy_kwh>0.000001);
    const costPartial=(owner,row)=>energyPartial(owner,row)||row?.cost==null||
      row?.quality==="partial_coverage"||row?.quality==="history_pending"||row?.quality==="mixed_price_basis_or_currency";
    const points=(owner,pick,partial)=>bins.map((bin,i)=>{
      const row=owner.rows[i],y=pick(row);
      return {x:bin.x,y:Number.isFinite(y)?y:null,
        qualification:Number.isFinite(y)&&partial(owner,row)?mcTr("Partial coverage"):"",
        start:bin.first,end:bin.last};
    });
    const panel=mcEl("section","finance-chart-panel");
    panel.append(mcEl("h4","",mcTr("Consumption and cost over time")));
    if(range.finance_hourly&&!source.matches_period)
      panel.append(mcEl("p","plan-caution",mcTr("Hourly coverage differs from the period total; only qualified hourly evidence is shown.")));
    const from=bins[0].first,until=bins[bins.length-1].last;
    const fmt=new Intl.DateTimeFormat(undefined,{timeZone:d.timezone||"UTC",
      ...(range.finance_hourly?{hour:"2-digit",minute:"2-digit",hourCycle:"h23",timeZoneName:"shortOffset"}:
        until-from>45*86400000?{month:"short",year:"2-digit"}:{day:"numeric",month:"short"})});
    const renderChart=(title,unit,series)=>{
      series=series.filter(item=>item.data.some(point=>Number.isFinite(point.y)));
      if(!series.length)return false;
      const chart=mcEl("div","finance-chart");
      chart.append(mcEl("h4","",title));
      const plot=mcEl("div","chart");
      const options=mcApexCommon(from,until,215,"MultiCharge "+title);
      options.chart.type="bar";
      options.chart.zoom={enabled:false};
      options.chart.toolbar={show:false};
      options.colors=series.map(item=>item.color);
      options.series=series.map(({name,data})=>({name,data}));
      options.stroke={width:0};
      options.fill={type:"solid",opacity:.78};
      options.plotOptions={bar:{columnWidth:"68%",borderRadius:2}};
      options.xaxis={type:"numeric",min:from,max:until,tickAmount:4,
        labels:{formatter:value=>fmt.format(new Date(Number(value)))}};
      // Do not clamp negative costs or negative reconciliation evidence.
      options.yaxis=[{decimalsInFloat:2,labels:{formatter:value=>Number(value).toFixed(2)}}];
      options.tooltip.shared=false;options.tooltip.intersect=false;
      options.tooltip.x={formatter:value=>fmt.format(new Date(Number(value)))};
      options.tooltip.y={formatter:(value,{seriesIndex,dataPointIndex,w})=>{
        if(!Number.isFinite(value))return mcTr("Unknown");
        const point=w?.config?.series?.[seriesIndex]?.data?.[dataPointIndex];
        return Number(value).toFixed(3)+" "+unit+(point?.qualification?" · "+point.qualification:"");
      }};
      options.noData={text:mcTr("No data")};
      mcMountApex(plot,options);chart.append(plot,plot._mcLegend);panel.append(chart);
      return true;
    };
    // Costs of distinct currencies get distinct axes. Different valuation
    // bases remain separate labelled series, never summed in the browser.
    const signatures=new Map();
    for(const owner of displayed)for(const row of owner.rows){
      if(amount(row)===null)continue;
      if(!signatures.has(row.currency))signatures.set(row.currency,new Set());
      signatures.get(row.currency).add(row.basis);
    }
    let anyCost=false;
    for(const [currency,bases] of signatures){
      const series=displayed.flatMap(owner=>[...bases].map(basis=>({
        name:owner.label+" · "+mcPriceBasis(basis),color:owner.color,
        data:points(owner,row=>row?.currency===currency&&row?.basis===basis?amount(row):null,costPartial)
      })));
      anyCost=renderChart(mcTr("Charging cost")+" · "+currency,currency,series)||anyCost;
    }
    if(!anyCost)panel.append(mcEl("p","muted small",mcTr("Cost valuation unavailable")));
    if(!renderChart(mcTr("Consumption")+" · kWh","kWh",displayed.map(owner=>({
        name:owner.label,color:owner.color,data:points(owner,row=>energy(owner,row),energyPartial)
      }))))panel.append(mcEl("p","muted small",mcTr("No data")));
    container.append(panel);
  }
  financeDrilldown(container,kind,id,periods){
    const view=this._financeView;
    const rangeButtons=mcEl("div","chips");
    for(const [period,label] of [["today","Today"],["month","This month"],["year","This year"],["custom","Custom period"]]){
      const button=mcButton(label,()=>{
        if(period==="custom"){
          const [first,last]=this.financeBounds(view.period);
          view.customDraft={first,last};this.render();return;
        }
        this.selectFinancePeriod(period);
      });
      if(view.period===period)button.className="active";button.setAttribute("aria-pressed",String(view.period===period));rangeButtons.append(button);
    }
    container.append(rangeButtons);
    if(view.customDraft){
      const fields=mcEl("div","row");
      fields.setAttribute("data-finance-custom","");
      const draft=view.customDraft;
      const first=this.field(fields,"Start",draft.first||"","date"),last=this.field(fields,"End",draft.last||"","date");
      const apply=mcButton("Apply period",()=>{
        if(first.value&&last.value&&first.value<=last.value)this.selectFinancePeriod("custom",first.value,last.value);
      });
      const stage=()=>{draft.first=first.value;draft.last=last.value;apply.disabled=!draft.first||!draft.last||draft.first>draft.last;};
      for(const field of [first,last]){field.addEventListener("input",stage);field.addEventListener("change",stage);}
      stage();
      fields.append(apply,mcButton("Cancel",()=>{view.customDraft=null;this.render();}));container.append(fields);
    }else if(view.period==="custom"){
      container.append(mcEl("p","muted small",mcTr("Selected period")+" · "+view.rangeStart+" — "+view.rangeEnd));
    }
    if(view.rangeLoading)container.append(mcEl("p","muted small",mcTr("Loading")));
    if(view.rangeError)container.append(mcEl("p","plan-caution",view.rangeError));
    const range=view.range?.configuration_revision===this._data.configuration_revision?view.range:null;
    const source=range||this._data;
    const period=range?"selected":view.period;
    const total=source.period_costs?.controller?.site?.[period]||(!range?periods[period]:null);
    const groupButtons=mcEl("div","chips");
    for(const [value,label] of [["total","Total"],["asset","By vehicle"],["charger","By charger"]]){
      const button=mcButton(label,()=>{view.group=value;view.owner="";view.unattributed=false;this.render();});
      if(view.group===value)button.className="active";button.setAttribute("aria-pressed",String(view.group===value));groupButtons.append(button);
    }
    container.append(groupButtons);
    if(!total){container.append(mcEl("p","muted small",mcTr("No data")));const sessions=mcEl("div");this.financeSessions(sessions,view,kind,id,period,source);this.disclosure(container,"finance:sessions","Charging sessions",sessions,view.day||"");return;}
    const totals=mcEl("div","grid finance-totals");
    const basis=mcPriceBasis(total.basis);
    const energyPartial=total.days_partial>0||total.days_available<total.days_expected||
      total.expected_seconds>total.observed_seconds+0.001;
    const mixed=total.quality==="mixed_price_basis_or_currency";
    const quality=mixed?mcTr("Mixed price basis or currency"):
      total.cost==null||energyPartial?mcTr("Partial coverage"):"";
    totals.append(mcMetric("Energy",this.financeEnergy(total),energyPartial?mcTr("Partial coverage"):""),
      mcMetric("Charging cost",this.financeAmount(total),mixed?quality:basis),
      mcMetric("Average charging price",mcPlanRate(total.average_price_per_kwh,total.currency)||"—",basis),
      mcMetric("Priced energy",Number.isFinite(total.covered_energy_kwh)?total.covered_energy_kwh.toFixed(2)+" kWh":"—"));
    container.append(totals);
    const coverage=mcEl("div");this.financePeriodRow(coverage,"Site total",total);
    this.disclosure(container,"finance:coverage","Data quality",coverage,quality||basis);
    if(range)container.append(mcEl("p","muted small",mcTr("Finance snapshot")+" · "+mcTime(range.snapshot_at,this._data.timezone)));
    if(view.group!=="total"){
      const owners=source.period_costs?.[view.group]||{};
      const configured=this._data.configuration?.[view.group==="asset"?"assets":"chargers"]||[];
      const labelOf=uid=>mcFinanceOwnerName(uid,configured,Object.keys(owners));
      const remaining=source.period_reconciliation?.[period]?.[view.group];
      const showRemaining=()=>{
        if(!remaining||(remaining.energy_kwh===0&&remaining.covered_cost===0))return;
        const line=mcEl("div","finance-group-row");
        const label=remaining.quality==="unattributed_energy"?"Vehicle unknown / unreconciled":"Unreconciled";
        const hasResidual=[remaining.energy_kwh,remaining.covered_cost].some(v=>Number.isFinite(v)&&v!==0);
        const heading=view.group==="asset"&&hasResidual?mcButton(mcTr(label),()=>{view.unattributed=true;view.owner="";this.render();},view.unattributed?"active":""):mcEl("span","",mcTr(label));
        line.append(heading,mcEl("span","",Number.isFinite(remaining.energy_kwh)?remaining.energy_kwh.toFixed(3)+" kWh":"—"),mcEl("strong","",this.financeAmount(remaining)));
        container.append(line);
      };
      if(view.owner||view.unattributed){
        container.append(mcButton("Back to groups",()=>{view.owner="";view.unattributed=false;this.render();}));
        if(view.unattributed)showRemaining();
        else this.financePeriodRow(container,labelOf(view.owner),owners[view.owner]?.[period]);
      }else{
        for(const [uid,rows] of Object.entries(owners)){
          const row=rows[period];
          if(!row||!(row.observed_seconds>0)||row.observed_energy_kwh===0&&row.covered_cost==null)continue;
          this.financePeriodRow(container,labelOf(uid),row,()=>{view.owner=uid;view.unattributed=false;this.render();});
        }
        showRemaining();
      }
    }
    if(range?.finance_slices?.length){
      this.financeChart(container,range,view);
      const timeline=mcEl("section","finance-time-breakdown");
      const dimension=view.owner?view.group:"controller",uid=view.owner||"site";
      for(const slice of range.finance_slices){
        const drill=()=>{
          if(slice.start===slice.end){view.day=slice.start;void this.loadFinanceDay(view,slice.start);}
          else this.selectFinancePeriod("custom",slice.start,slice.end);
        };
        if(view.unattributed){
          const residual=range.period_reconciliation?.[slice.key]?.asset;
          const line=mcEl("div","finance-period-row");
          line.append(mcButton(slice.key,drill),mcEl("span","",Number.isFinite(residual?.energy_kwh)?residual.energy_kwh.toFixed(2)+" kWh":"—"),mcEl("strong","",this.financeAmount(residual)));
          timeline.append(line);
        }else this.financePeriodRow(timeline,slice.key,range.period_costs?.[dimension]?.[uid]?.[slice.key],drill);
      }
      this.disclosure(container,"finance:time-breakdown","Details",timeline);
    }
    const sessions=mcEl("div");this.financeSessions(sessions,view,kind,id,period,source);
    this.disclosure(container,"finance:sessions","Charging sessions",sessions,view.day||"");
  }
  openFinance(kind,id,day=null){
    if(!this.guardDraftNavigation())return;
    const view=this._financeView;
    view.customDraft=null;view.sessionDraft=null;
    view.period=day?"custom":"today";if(day){view.rangeStart=day;view.rangeEnd=day;}view.group=kind==="controller"?"total":kind;
    view.owner=kind==="controller"?"":id;view.unattributed=false;
    view.day="";view.history=null;view.error="";view.loading=false;
    view.generation=(view.generation||0)+1;
    this._tab="Finance & Consumption";
    this.refreshFinancePeriod();
    if(day){view.day=day;void this.loadFinanceDay(view,day);}
    if(this._queryScope){if(this._loading)this._refreshPending=true;else{this._last=0;void this.load();}}
  }
  finance(container){
    this.title(container,"Finance & Consumption");
    const panel=mcEl("section","card financial-details");
    const periods=this._data.period_costs?.controller?.site||{};
    this.financeDrilldown(panel,"controller","site",periods);
    container.append(panel);
  }
  financialSummary(container,kind,id,detailsTarget=container){
    const periods=this._data.period_costs?.[kind]?.[id]||{};
    const sessions=this._data.session_costs?.[kind]?.[id]||{};
    const details=mcEl("div","financial-summary");
    for(const [phase,label] of [["active","Active session cost"]]){
      const session=sessions[phase];
      if(!session)continue;
      mcPair(details,mcTr(label),this.formatCost(session));
      if(session.quality==="partial_observation")details.append(mcEl("p","muted small",mcTr("Incomplete start/end or source coverage · observed portion only")));
    }
    // Today uses independent energy coverage and monetary coverage. Never
    // substitute priced energy for total observed charging energy.
    const row=periods.today;
    const observed=Number.isFinite(row?.observed_energy_kwh)&&row.observed_seconds>0;
    const energyPartial=observed&&(row.observed_seconds+0.001<row.expected_seconds||
      (kind==="asset"&&row.unattributed_energy_kwh>0.000001));
    const monetary=row?.cost??row?.covered_cost;
    const formatted=mcCurrency(monetary,row?.currency);
    const moneyKnown=formatted!==null;
    const moneyPartial=moneyKnown&&row.cost==null;
    const estimate=moneyKnown&&(row.basis!=="effective"||row.quality==="qualified_reference_estimate");
    const amount=moneyKnown?(estimate?"≈ ":"")+formatted:"—";
    const headline=mcEl("div","financial-headline");
    for(const [label,value,qualification] of [
      ["Energy today",observed?row.observed_energy_kwh.toFixed(2)+" kWh":"—",energyPartial?"Partial coverage":observed?"":"Unknown"],
      ["Charging cost today",amount,moneyPartial?(mcTr("Partial coverage")+(estimate?" · "+mcTr("Reference estimate"):"")):estimate?"Reference estimate":moneyKnown?"":"Unknown"]
    ]){
      const cell=mcMetric(label,value,qualification,"",()=>this.openFinance(kind,id));
      cell.setAttribute("data-finance-owner",kind+":"+id);
      if(row?.end)cell.setAttribute("title",mcTr("Finance snapshot")+" · "+mcTime(row.end,this._data.timezone));
      headline.append(cell);
    }
    container.append(headline);
    if(details.children.length)detailsTarget.append(details);
    if(kind!=="controller"){
      const latest=(this._data.recent_completed_sessions||this._data.completed_sessions||[])
        .filter(row=>row.ended_at&&(kind==="charger"?row.charger_id===id:row.asset_id===id))
        .sort((a,b)=>String(b.ended_at).localeCompare(String(a.ended_at)))[0];
      if(latest){
        const day=this.financeDate(latest.ended_at);
        const recent=mcButton("Last charging session",()=>this.openFinance(kind,id,day));
        recent.className="finance-session-link";recent.setAttribute("title",mcTime(latest.ended_at,this._data.timezone));
        recent.setAttribute("data-finance-session-owner",kind+":"+id);detailsTarget.append(recent);
      }
    }
  }
  planCostLine(container,row,label){
    const energy=Number.isFinite(row.energy_kwh)?row.energy_kwh.toFixed(2)+" kWh":mcTr("Unknown");
    mcPair(container,mcTr(label),energy+" · "+this.formatCost(row));
  }
  sessionMetrics(container,row,observed,omitCost=false){
    const num=(v,unit,dec=2)=>typeof v==="number"&&Number.isFinite(v)?v.toFixed(dec)+" "+unit:mcTr("Unknown");
    const recovered=observed?null:row.recovered_meter;
    const physical=row.financial;
    const hasPhysical=physical?.session_energy_kwh!==undefined;
    const physicalQuality=physical?.session_energy_quality;
    const measured=["measured_receipt","receipt_reported","recovered_meter","observed_native_meter"].includes(physicalQuality);
    const meter=hasPhysical?(measured?physical.session_energy_kwh:null):
      (observed?row.meter_energy_kwh:(row.actual_energy_kwh??recovered?.meter_energy_kwh));
    const derived=hasPhysical?(!measured?physical.session_energy_kwh:null):row.observed_energy_kwh;
    const duration=observed?row.observed_duration_minutes:(row.elapsed_minutes??row.duration_minutes);
    const avg=row.average_power_kw??(typeof meter==="number"&&duration>0?meter*60/duration:null);
    // A clipped external run retains its observed portion, not a full total.
    const portion=row.observed_portion??(observed&&hasPhysical&&
      physicalQuality==="partial_observation"&&Number.isFinite(row.observed_energy_kwh)?
      {energy_kwh:row.observed_energy_kwh,duration_minutes:row.observed_duration_minutes}:null);
    const partial=(label,value)=>mcTr(label)+(Number.isFinite(value)?" · "+mcTr("Partial coverage"):"");
    const grid=mcEl("div","session-metrics");
    const metrics=[
      [meter==null&&derived==null&&Number.isFinite(portion?.energy_kwh)?
        partial("Measured energy",portion.energy_kwh):
        physicalQuality==="recovered_meter"||(!hasPhysical&&recovered&&row.actual_energy_kwh==null)?"Recovered meter energy":
        typeof meter!=="number"&&typeof derived==="number"&&
        (hasPhysical?physicalQuality!=="reconciled_native_meter":row.energy_evidence!=="reconciled_native_meter")?"Power-derived energy":"Measured energy",
        num(meter??derived??portion?.energy_kwh,"kWh",physical?.energy_comparison==="different_energy_basis"?3:2)],
      [observed?"Duration":"Elapsed time",typeof duration==="number"&&duration>0&&duration<1?
        num(Math.max(1,Math.round(duration*60)),"s",0):num(duration,"min",1)],
      [avg==null?partial("Average power",portion?.average_power_kw):"Average power",num(avg??portion?.average_power_kw,"kW")],
      [row.peak_power_kw==null?partial("Peak power",portion?.peak_power_kw):"Peak power",num(row.peak_power_kw??portion?.peak_power_kw,"kW")],
      [typeof row.cost==="number"?"Verified energy cost":typeof row.estimated_variable_cost==="number"?"Indicative variable energy cost":"Estimated energy cost",
        num(row.cost??row.estimated_cost??row.estimated_variable_cost,
        row.currency??row.estimated_cost_currency??row.estimated_variable_cost_currency??"")]];
    if(Number.isFinite(row.observed_draw_minutes))
      metrics.splice(2,0,[row.draw_duration_quality==="partial_power_history"?
        partial("Observed draw time",row.observed_draw_minutes):"Observed draw time",num(row.observed_draw_minutes,"min",1)]);
    for(const [label,value] of (omitCost?metrics.slice(0,-1):metrics)){
      const cell=mcEl("div","goal-metric");cell.append(mcEl("span","muted small",mcTr(label)),mcEl("strong","",value));grid.append(cell);
    }
    container.append(grid);
    if(portion){
      const coverage=[];
      if(meter==null&&derived==null&&Number.isFinite(portion.energy_kwh))
        coverage.push(mcTr("Measured energy")+": "+num(portion.duration_minutes,"min",1));
      if(row.peak_power_kw==null&&Number.isFinite(portion.peak_power_kw))
        coverage.push(mcTr("Peak power")+": "+num(portion.power_duration_minutes,"min",1));
      if(coverage.length)container.append(mcEl("p","muted small",mcTr("Partial coverage")+" · "+coverage.join(" · ")));
    }
    if(!omitCost&&typeof row.cost!=="number"&&(typeof row.estimated_cost==="number"||typeof row.estimated_variable_cost==="number"))
      container.append(mcEl("p","muted small",mcTr("Power-derived estimate, not a bill")+" · "+
        (row.estimated_cost_basis||"effective")));
    const meterTime=recovered?.meter_observed_at??(observed?row.meter_observed_at:null);
    if(meterTime)container.append(mcEl("p","muted small",
      "Meter reading · "+mcTime(meterTime,this._data.timezone)));
    if(observed&&!row.complete_observed_window)container.append(mcEl("p","plan-caution",
      "Incomplete start/end or source coverage · observed portion only"));
  }
  observedChargerActivity(card,charger,assetId=null){
    const host=mcEl("div");card.append(host);
    let previous=null;
    this.liveUpdate(()=>{
      const current=this.liveCharger(charger,assetId);
      const fresh=this._data.observations?.chargers?.[charger.id]?.power_kw;
      const row=current&&fresh?.quality==="ok"&&fresh.value>0.05&&!this._data.active_sessions?.[charger.id]?
        (this._data.observed_sessions||[]).filter(row=>row.charger_id===charger.id&&row.ongoing)
          .sort((a,b)=>String(b.ended_at).localeCompare(String(a.ended_at)))[0]:null;
      const signature=row?JSON.stringify([row,current.name,this._data.timezone]):"";
      if(signature===previous)return;
      previous=signature;host.hidden=!row;
      if(!row){host.replaceChildren();return;}
      const panel=mcEl("div","session-summary");
      panel.append(mcEl("strong","",mcTr("Observed charging now")),
        mcEl("p","muted small",current.name+" · "+mcTime(row.started_at,this._data.timezone)+" · "+mcTr("Vehicle unknown")));
      this.sessionMetrics(panel,row,true,true);
      host.replaceChildren(panel);
    });
  }
  chargerElectricalEvidence(card,charger){
    // Native metadata, configured preferences and effective operating limits
    // are separate evidence. Read-only users can inspect each without an
    // edit route, and a missing effective range never falls back to nominal.
    const setup=this._data.charger_setup?.[charger.id]||{};
    const bounds=setup.effective_current||{};
    if(charger.kind==="variable_current"){
      const format=b=>b?.min_current_a!=null&&b?.max_current_a!=null?
        b.min_current_a+"–"+b.max_current_a+" A"+(b.current_step_a!=null?" · "+b.current_step_a+" A step":""):mcTr("Unknown");
      mcPair(card,"Effective current range",format(bounds));
      mcPair(card,"Operating current range",format(setup.operating_current));
      const range=setup.operating_power_kw;
      mcPair(card,"Operating power range",Number.isFinite(range?.min)&&Number.isFinite(range?.max)?
        range.min.toFixed(2)+"–"+range.max.toFixed(2)+" kW":mcTr("Unknown"));
      if(setup.current_capability_reason)mcPair(card,"Reason",mcReason(setup.current_capability_reason));
      if(setup.missing_electrical?.length)
        card.append(mcEl("p","plan-caution",mcTr("Check charger phases and voltage")+" · "+
          setup.missing_electrical.map(f=>mcTr(MC_OWNER_NAMES[f]||f)).join(", ")));
      mcPair(card,"Native device current range",format(setup.native_current));
      mcPair(card,"Configured current range",format(setup.configured_current));
      if(setup.native_current?.max_current_a!=null&&setup.configured_current?.max_current_a>setup.native_current.max_current_a)
        card.append(mcEl("p","plan-caution","Configured maximum exceeds native hardware range; correct the setting."));
    }
    // Wiring and circuit declarations belong to the Charger, not native
    // current metadata. Show the runtime projection without a browser conversion.
    const electrical=setup.effective_electrical||{};
    for(const field of ["phase_count","voltage_v","phase_ids","circuit_id","circuit_limit_a","fixed_current_a"]){
      if(field==="fixed_current_a"&&charger.kind==="variable_current")continue;
      mcPair(card,MC_OWNER_NAMES[field],mcOwnerReadValue(electrical[field],field,this._data.timezone));
    }
  }
  chargerSetup(card,charger,showEntry=true){
    const setup=this._data.charger_setup?.[charger.id];
    if(!setup)return;
    const key="charger:"+charger.id+":setup";
    const proposal=setup.proposed_missing||{};
    const fields=Object.keys(proposal);
    const required=["control_entity","power_entity"];
    if(charger.kind==="variable_current")required.push("current_control_entity","connected_entity");
    const absent=required.filter(f=>!charger[f]);
    if(absent.length)card.append(mcEl("p","muted small","Unbound sources · "+
      absent.map(f=>mcTr(MC_OWNER_NAMES[f]||f)).join(", ")));
    if(this._editingField===key)card.append(mcEl("p","muted small",mcTr("Select the cumulative import register, not a counter that resets per session or interval.")));
    if(this._editingField===key&&charger.kind==="variable_current"&&!charger.current_readback_entity)
      card.append(mcEl("p","muted small","Independent current sensor optional when qualified power readback suffices."));
    if(this._editingField!==key){
      if(showEntry)card.append(mcButton(mcTr("Review charger setup")+(fields.length?" ("+fields.length+" "+mcTr("suggestions")+")":""),()=>{
        if(this._unsavedInput)return;
        this._open="";this._editingField=key;this._settingsFeedback=null;this.render();
      }));
      return;
    }
    const panel=mcEl("div","dashboard-field-edit");
    const revision=this.settingsRevision();
    panel.append(mcEl("h4","","Charger setup"));
    panel.append(mcEl("p","muted small",setup.device_matched?
      "Native device matched. Review proposed sources and limits before Save.":
      "No native device match; choose sources explicitly."));
    const readers={};
    const draft={...charger,...proposal};
    const primary=mcEl("div","setup-fields");
    const advanced=mcEl("details","owner-group");
    advanced.open=Boolean(setup.missing_electrical?.length);
    advanced.append(mcEl("summary","","Electrical limits & optional sources"));
    const secondary=mcEl("div","setup-fields");advanced.append(secondary);
    const editable=["control_entity","connected_entity","power_entity","energy_entity","session_entity"];
    if(charger.kind==="variable_current")editable.push("current_control_entity",
      "current_readback_entity","min_current_a","max_current_a","current_step_a");
    editable.push("rated_power_kw","phase_count","voltage_v");
    for(const field of editable){
      if(Object.hasOwn(proposal,field))
        panel.append(mcEl("p","muted small","Suggested · "+mcTr(MC_OWNER_NAMES[field]||field)));
      else if((setup.candidates?.[field]||[]).length>1&&!charger[field])
        panel.append(mcEl("p","muted small","Multiple native candidates · "+
          setup.candidates[field].join(", ")));
      const target=["control_entity","connected_entity","power_entity","current_control_entity","energy_entity"].includes(field)?primary:secondary;
      readers[field]=this.dashboardFieldControl(target,"charger",draft,field);
    }
    panel.append(primary,advanced);
    const actions=mcEl("div","dashboard-edit-actions");
    const save=mcButton("Save charger setup",async()=>{
      const changes={};
      try{
        for(const [field,read] of Object.entries(readers)){
          const value=read();
          if((charger[field]??null)!==value)changes[field]=value;
        }
        if(!Object.keys(changes).length){this._editingField="";this.render();return;}
        await this.saveSettings("charger",charger.id,changes,"save",true,revision,panel);
      }catch(error){
        this._settingsFeedback={status:"rejected",message:String(error.message)};
        this.showEditError(panel);
      }
    });
    save.disabled=this._settingsBusy||Boolean(this._pendingSettings);
    actions.append(save,mcButton("Cancel",()=>{this._editingField="";this.render();}));
    panel.append(actions);card.append(panel);
  }
  chargers(container){
    const d=this._data,chargers=d.configuration.chargers||[],observations=(d.observations||{}).chargers||{};
    this.title(container,mcTr("Chargers")+" ("+chargers.length+")");
    this.feedback(container);
    if(!chargers.length)this.notice(container,"No charging points",false);
    if(this.canEditSettings()){
      if(this._createCharger)this.dashboardChargerCreate(container);
      else container.append(mcButton(mcTr("Add charger"),()=>{
        this._createCharger=true;this.render();
      }));
    }
    const chargerCards=mcEl("div","object-grid");container.append(chargerCards);
    for(const c of chargers){
      const obs=observations[c.id]||{};
      const card=mcEl("div","card object-card topic-card");
      const folds=mcEl("div");
      card.setAttribute("data-mc-object","charger:"+c.id);
      if(this._open==="charger:"+c.id||this._editingField.startsWith("charger:"+c.id+":"))card.className+=" expanded";
      const head=mcEl("div","row");head.append(mcIconLabel(mcEl("h3","",c.name),c.name,c.kind==="on_off"?"power-socket-eu":"ev-station"),this.operationalIndicator(c));
      card.append(head);
      this.controlLabel(card,c);
      const chip=mcEl("div","plan-key"),dot=mcEl("span","plan-swatch");
      dot.style.background=mcOwnerColor("charger",c.id,d.configuration,d.plan_palette);
      chip.append(dot,mcEl("span","muted small",mcTr("Plan color")+" · "+mcTr(c.plan_color||"blue")));
      const states=(d.charger_states||{})[c.id]||{};
      const activation=states.activation==="active"?"Active":states.activation==="inactive"?"Inactive":"Unknown";
      const connection=states.connection_state==="asset_connected"?
        (states.connection_basis==="user_confirmed"?"Asset connected (user confirmed)":"Asset connected"):
        states.connection_state==="no_asset_connected"?"No asset connected":"Unknown";
      const activity={charging:"Charging",paused:"Paused",stopped:"Stopped"}[states.charging_session]||"Unknown";
      const readiness={ready:"Ready",waiting:"Waiting",error:"Error",unavailable:"Unavailable"}[states.charging_state]||"Unknown";
      const stateGrid=mcEl("div","charger-state-grid");
      for(const [label,value] of [["Activation",activation],["Connection state",connection],
          ["Charging session",activity],["Charging state",readiness]]){
        const cell=mcEl("div","goal-metric");
        cell.append(mcEl("span","muted small",mcTr(label)),mcEl("strong","",mcTr(value)));
        stateGrid.append(cell);
      }
      const stateDetails=mcEl("div");stateDetails.append(chip,stateGrid);
      this.chargerElectricalEvidence(stateDetails,c);
      const stateKey="charger:"+c.id+":states";
      if(["charger:"+c.id+":setup","charger:"+c.id+":control_owner"].includes(this._editingField))this._folds[stateKey]=true;

      if(this._settingsFeedback?.status==="confirmed"&&this._settingsFeedback.scope==="charger"&&
          this._settingsFeedback.targetId===c.id)this.feedback(card);
      if(states.reason&&states.charging_state!=="ready")
        stateDetails.append(mcEl("p","muted small",mcReason(states.reason)));
      if(states.switch_state==="on"&&activity==="Unknown")
        card.append(mcEl("p","muted small",mcTr("Switch on · charging not measured")));
      this.actualPower(card,c);
      const powerRange=d.charger_setup?.[c.id]?.operating_power_kw;
      if(c.kind==="variable_current")mcPair(card,"Operating power range",
        Number.isFinite(powerRange?.min)&&Number.isFinite(powerRange?.max)?
          powerRange.min.toFixed(2)+"–"+powerRange.max.toFixed(2)+" kW":mcTr("Unknown"));
      if(Number.isFinite(c.rated_power_kw))mcPair(card,"Rated power",c.rated_power_kw.toFixed(2)+" kW");
      // Keep the one native assignment control next to the selected asset's
      // goal, rather than showing an unidentified battery percentage first.
      this.chargerQuickSelection(card,c);
      const assignedAsset=(d.configuration.assets||[]).find(asset=>asset.id===c.asset);
      if(assignedAsset){
        this.vehicleSummary(card,assignedAsset,c);
        this.goalAssessment(card,assignedAsset,c);
      }
      this.financialSummary(card,"charger",c.id,folds);
      if(this.canEditSettings()){
        stateDetails.append(mcButton(mcTr("Change activation"),()=>{
          if(this._unsavedInput)return;
          this._settingsFeedback=null;this._editingField="";this._open="charger:"+c.id;
          this._folds["charger:"+c.id+":Identity & ownership"]=true;this.render();
        }));
        const setup=d.charger_setup?.[c.id];
        const setupNeeded=Boolean(setup&&(states.operational_status?.status==="problem"||Object.keys(setup.proposed_missing||{}).length||setup.missing_electrical?.length||!c.control_entity||!c.power_entity));
        this.chargerSetup(stateDetails,c,!setupNeeded);
        if(setupNeeded&&this._editingField!=="charger:"+c.id+":setup"){
          card.append(mcButton("Review charger setup",()=>{
            if(this._unsavedInput)return;
            this._open="";this._folds[stateKey]=true;this._editingField="charger:"+c.id+":setup";this._settingsFeedback=null;this.render();
          }));
        }
      }
      // The owning native chooser already displays the assigned vehicle.
      const identity=(d.connection_identity||{})[c.id]||null;
      if(obs.connected?.quality==="ok"&&obs.connected.value===true&&
          (!identity||identity.asset_id!==c.asset))
        mcPair(card,mcTr("Connected vehicle"),mcTr("Vehicle unknown"));
      const detailedActions=mcEl("div","topic-action-details");
      const powerLimits=mcEl("div","charger-limits");
      if(c.kind==="variable_current"){
        for(const [field,label] of [["set_charging_power_kw","Set charging power"]]){
          const session=d.active_sessions?.[c.id];
          const kw=field==="set_charging_power_kw"?(session?.target_current_a!=null&&c.voltage_v&&c.phase_count?session.target_current_a*c.voltage_v*c.phase_count/1000:null):c[field];
          if(field==="set_charging_power_kw"){
            // Resident session limits are edited once, in the shared session editor.
            if(session?.resident_override){mcPair(powerLimits,mcTr(label),kw==null?mcTr("Not set"):Number(kw).toFixed(2)+" kW");continue;}
            this.nativeNumberEditor(powerLimits,"charger",c.id,field,label,kw,"kW");
            if(!this.canEditSettings()||!this.ownerEntity("charger",c.id,field))mcPair(powerLimits,mcTr(label),kw==null?mcTr("Not set"):Number(kw).toFixed(2)+" kW");
          }
        }
      }else mcPair(powerLimits,mcTr("Charging power control"),mcTr("On/off only"));
      detailedActions.append(powerLimits);
      const detail=mcEl("div","details");
      if(this._open==="charger:"+c.id){
        detail.append(detailedActions);
        detail.append(mcEl("h4","",mcTr("Physical Charger & verified sources")));
        if(states.switch_state==="on"||(obs.power_kw?.quality==="ok"&&obs.power_kw.value>0.05))
          detail.append(mcEl("p","plan-caution",mcTr("Stop charging with the current owner before changing activation")));
        // Technical details already expose qualified native/configured/
        // effective current evidence. This owner editor retains all settings.
        mcPair(detail,"Source state",obs.power_kw?mcTr(obs.power_kw.quality==="ok"?"Ready":"Unavailable"):"Unknown");
        const actual=(d.command_outcomes||{})[c.id]||{};
        mcPair(detail,"Status",mcTr(actual.status==="confirmed"?"Confirmed":actual.status==="rejected"?"Rejected":actual.status==="execution_unknown"?"Unavailable":"No action"));
        if(actual.reason)mcPair(detail,"Reason",mcReason(actual.reason));
        if(actual.readback_at)mcPair(detail,"Measured confirmation",mcTime(actual.readback_at,d.timezone));
        this.ownerFacts(detail,"charger",c,["asset","dedicated_asset_id"]);
      }

      const block=mcEl("div","topic-quick");
      const controls=mcEl("div","topic-actions charge-controls");
      this.chargingQuickActions(controls,c);
      if(controls.children.length)block.append(controls);
      card.append(block);
      this.manualChargingPanel(card,c);
      this.chargingCommandFeedback(card,c);
      this.activeSessionDetails(card,c);
      this.observedChargerActivity(card,c);
      card.append(...Array.from(folds.children));
      this.ownerDetails(card,"charger",c,detail);
      this.disclosure(card,stateKey,"Technical details",stateDetails);
      if(this.compactOwner(c))card.className+=" compact-owner";
      chargerCards.append(card);
    }
  }

  openYamlEditor(){
    if(!this._data)return;
    this._yamlEditorOpen=true;
    this._yamlBaselineRevision=this.settingsRevision();
    this._yamlCommittedRevision=null;
    this.render();
  }
  yamlEditor(container){
    if(!this._yamlEditorOpen||!this._data)return;
    const panel=mcEl("section","yaml-editor");
    panel.append(mcEl("h3","","Complete site configuration · YAML / JSON"));
    if(this._hass?.user?.is_admin===false)panel.append(mcEl("p","plan-caution",mcTr("Save requires Home Assistant administrator permission")));
    if(this._data.configuration_managed_by_yaml)panel.append(mcEl("p","plan-caution",mcTr("Legacy file-owned configuration is read-only; migrate once to GUI ownership")));
    const editor=mcEl("textarea","");
    editor.setAttribute("aria-label","YAML or JSON configuration");
    editor.setAttribute("spellcheck","false");
    editor.setAttribute("rows","22");
    editor.value=JSON.stringify(this.savedConfig(),(key,value)=>key==="physical_commissioned"?undefined:value,2);
    const notice=mcEl("p","message");
    notice.setAttribute("role","status");
    const buttons=mcEl("div","yaml-actions");
    editor.addEventListener("input",()=>{
      notice.textContent="";
      notice.setAttribute("role","status");
    });
    const save=mcButton("Save",async ()=>{
      if(this._settingsBusy)return;
      this._settingsBusy=true;
      save.disabled=true;
      notice.textContent="Saving…";
      try{
        const result=await this._hass.callWS({
          type:"robotix_multicharge/yaml_configuration",
          yaml_text:editor.value,
          expected_revision:this._yamlBaselineRevision
        });
        if(result.status!=="accepted_unconfirmed"||!result.expected_revision)
          throw Error("Save not accepted");
        this._yamlCommittedRevision=result.expected_revision;
        this._settingsFeedback={status:"accepted_unconfirmed",message:"Pending"};
        this._last=0;
        await this.load();
        if(!this._yamlCommittedRevision){
          // An explicit Save is the only reason to close a focused editor.
          this.render();
          return;
        }
        notice.textContent="Save accepted; Home Assistant readback pending. Refresh to verify.";
      }catch(error){
        this._yamlCommittedRevision=null;
        const reason=String(error?.message||error?.code||"Unavailable");
        mcIconLabel(notice,"Save rejected: "+reason,"alert-circle-outline","bad");
        notice.setAttribute("role","alert");
      }finally{
        this._settingsBusy=false;
        save.disabled=false;
      }
    });
    const cancel=mcButton("Cancel",()=>{
      this._yamlEditorOpen=false;
      this._yamlCommittedRevision=null;
      this._yamlBaselineRevision=null;
      this.render();
    });
    buttons.append(save,cancel);
    panel.append(editor,buttons,notice);
    container.append(panel);
  }
  settings(container){
    const d=this._data,c=d.configuration||{},ctl=c.controller||{};
    this.title(container,"Settings");
    const toolbar=mcEl("div","settings-toolbar");
    toolbar.append(mcButton(this._yamlEditorOpen?"Close YAML editor":"Edit YAML",()=>{
      if(this._yamlEditorOpen){
        this._yamlEditorOpen=false;
        this._yamlCommittedRevision=null;
        this.render();
      }else this.openYamlEditor();
    }));
    const expert=mcEl("div");expert.append(toolbar);
    if(this._yamlEditorOpen){this._folds["controller:expert"]=true;this.yamlEditor(expert);}
    if(d.configuration_managed_by_yaml)mcPair(
      container,"Configuration",
      "Legacy file-owned configuration is read-only; migrate once to GUI ownership"
    );
    this.feedback(container);
    if(!this._yamlEditorOpen){
      const selected=this._settingsOpen;
      if(selected){
        this._folds["controller:"+ctl.id+":"+selected]=true;
        this._settingsOpen="";
      }
      const settingsGrid=mcEl("div","settings-grid");
      this.ownerFacts(settingsGrid,"controller",ctl);
      container.append(settingsGrid);
    }
    const diagnostics=mcEl("div");
    const tariff=d.observations?.sources||{};
    mcPair(diagnostics,"Forecast source",tariff.tariff_source?mcEntityReference(tariff.tariff_source):mcTr("Not set"));
    mcPair(diagnostics,"Forecast intervals",Number.isInteger(tariff.tariff_slot_count)?tariff.tariff_slot_count:mcTr("Unknown"));
    mcPair(diagnostics,"Prices available until",tariff.tariff_coverage_until?mcTime(tariff.tariff_coverage_until,d.timezone):mcTr("Unknown"));
    mcPair(diagnostics,"Forecast price basis",mcPriceBasis(tariff.tariff_basis));
    mcPair(diagnostics,"Tariff",mcReason(tariff.tariff_quality));
    if(tariff.tariff_tomorrow_quality)mcPair(diagnostics,"Tomorrow",tariff.tariff_tomorrow_quality==="OK"?mcTr("Ready"):mcReason(tariff.tariff_tomorrow_quality));
    mcPair(diagnostics,"Solar",mcReason(tariff.solar_quality));
    mcPair(diagnostics,"Capacity",mcReason(tariff.binding_quality));
    for(const [field,label,unit] of [
      ["solar_power","Solar production","kW"],["home_power","Home consumption","kW"],
      ["grid_power","Grid power","kW"],["available_solar_kw","Available surplus","kW"],
      ["current_export_price","Current export price",""]
    ]){
      const reading=tariff[field];
      const qualified=["ok","OK"].includes(reading?.quality)&&Number.isFinite(reading?.value);
      const value=qualified?(unit?reading.value+" "+unit:mcPlanRate(reading.value,reading.currency)||mcTr("Unknown")):
        mcObservationMissing(reading);
      mcPair(diagnostics,label,value);
      if(!qualified&&reading?.reason)mcPair(diagnostics,"Reason",mcReason(reading.reason));
    }
    this.disclosure(container,"controller:integrations","Integrations",diagnostics);
    this.disclosure(container,"controller:expert","Complete object settings & sources",expert);
  }
}
// Keep the public Lovelace type; native sidebar never relies on a possibly old alias.
if(!customElements.get("robotix-multicharge-card"))customElements.define("robotix-multicharge-card",RobotixMultiChargeCard);
if(!customElements.get(MC_CARD_TAG))customElements.define(MC_CARD_TAG,class extends RobotixMultiChargeCard {});

/* Native HA sidebar view: reuse the one source-backed card and its six tabs.
 * No second state store, permissions model, or physical command channel.
 */
class RobotixMultiChargePanel extends HTMLElement {
  constructor(){
    super();
    this.attachShadow({mode:"open"});
    const style=document.createElement("style");
    style.textContent=`
      :host { display:block; min-height:100%; box-sizing:border-box; }
      .panel { max-width:1440px; margin:0 auto; padding:16px;
               box-sizing:border-box; }
      ${MC_CARD_TAG} { display:block; width:100%; }
      .ha-menu { display:grid; place-items:center; box-sizing:border-box; width:44px; height:44px;
        margin:0 0 8px; padding:0; border:1px solid var(--divider-color,#d1d5db);
        border-radius:50%; background:var(--card-background-color,#fff);
        color:var(--primary-text-color,#20252b); cursor:pointer; }
      .ha-menu[hidden] { display:none; }
      .ha-menu svg { width:24px; height:24px; fill:currentColor; }
      .ha-menu:focus-visible { outline:3px solid var(--primary-color,#1976d2); outline-offset:2px; }
      @media (max-width:600px) { .panel { padding:8px; } }
    `;
    this._content=document.createElement("main");
    this._content.className="panel";
    // Native custom panels have no Lovelace app header. Request the existing
    // Home Assistant drawer; never recreate sidebar routes or change card state.
    this._menu=document.createElement("button");
    this._menu.className="ha-menu";
    this._menu.setAttribute("type","button");
    this._menu.setAttribute("aria-label","Home Assistant menu");
    this._menu.hidden=true;
    const icon=document.createElementNS("http://www.w3.org/2000/svg","svg");
    icon.setAttribute("viewBox","0 0 24 24");icon.setAttribute("aria-hidden","true");
    const path=document.createElementNS("http://www.w3.org/2000/svg","path");
    path.setAttribute("d","M3 6h18v2H3zm0 5h18v2H3zm0 5h18v2H3z");
    icon.append(path);this._menu.append(icon);
    this._menu.addEventListener("click",()=>{
      if(!this._menu.hidden)this._menu.dispatchEvent(new CustomEvent("hass-toggle-menu",{bubbles:true,composed:true}));
    });
    this._card=document.createElement(MC_CARD_TAG);
    this._card.setConfig({});
    this._content.append(this._menu,this._card);
    this.shadowRoot.append(style,this._content);
  }
  set hass(value){
    this._hass=value;
    this.updateMenu();
    this._card.hass=value;
  }
  get hass(){return this._hass;}
  set panel(value){this._panel=value;}
  get panel(){return this._panel;}
  updateMenu(){
    const hass=this._hass;
    // Match HA sidebar visibility: narrow or explicitly hidden, but not kiosk
    // mode or an app that owns its own external sidebar.
    this._menu.hidden=!(hass&&(this._narrow||hass.dockedSidebar==="always_hidden")&&
      !hass.kioskMode&&hass.auth?.external?.config?.hasSidebar!==true);
    const label=hass?.localize?.("ui.sidebar.sidebar_toggle")||"Home Assistant menu";
    this._menu.setAttribute("aria-label",label);this._menu.setAttribute("title",label);
  }
  set narrow(value){this._narrow=value;this.updateMenu();}
  get narrow(){return this._narrow;}
  disconnectedCallback(){
    if(typeof this._card.disconnectedCallback==="function"){
      this._card.disconnectedCallback();
    }
  }
}
if(!customElements.get("robotix-multicharge-panel")){
  customElements.define("robotix-multicharge-panel",RobotixMultiChargePanel);
}
if(!customElements.get(MC_PANEL_TAG))customElements.define(MC_PANEL_TAG,class extends RobotixMultiChargePanel {});

window.customCards=window.customCards||[];
if(!window.customCards.some(c=>c.type==="robotix-multicharge-card")){
  window.customCards.push({type:"robotix-multicharge-card",name:"Robotix MultiCharge",description:"Charging plan"});
}
})();
