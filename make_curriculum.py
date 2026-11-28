# -*- coding: utf-8 -*-
"""Génère data/curriculum.txt : les questions que l'IA va étudier en ligne."""
import re

pays = {
 "Afghanistan":"Kaboul","Afrique du Sud":"Pretoria","Albanie":"Tirana","Algérie":"Alger","Allemagne":"Berlin",
 "Angola":"Luanda","Arabie saoudite":"Riyad","Argentine":"Buenos Aires","Arménie":"Erevan","Australie":"Canberra",
 "Autriche":"Vienne","Azerbaïdjan":"Bakou","Bangladesh":"Dhaka","Belgique":"Bruxelles","Bénin":"Porto-Novo",
 "Biélorussie":"Minsk","Bolivie":"La Paz","Bosnie":"Sarajevo","Botswana":"Gaborone","Brésil":"Brasilia",
 "Bulgarie":"Sofia","Burkina Faso":"Ouagadougou","Burundi":"Gitega","Cambodge":"Phnom Penh","Cameroun":"Yaoundé",
 "Canada":"Ottawa","Cap-Vert":"Praia","Chili":"Santiago","Chine":"Pékin","Chypre":"Nicosie","Colombie":"Bogota",
 "Comores":"Moroni","Congo":"Brazzaville","Corée du Sud":"Séoul","Costa Rica":"San José","Côte d'Ivoire":"Yamoussoukro",
 "Croatie":"Zagreb","Cuba":"La Havane","Danemark":"Copenhague","Djibouti":"Djibouti","Égypte":"Le Caire",
 "Émirats arabes unis":"Abou Dabi","Équateur":"Quito","Érythrée":"Asmara","Espagne":"Madrid","Estonie":"Tallinn",
 "Eswatini":"Mbabane","États-Unis":"Washington","Éthiopie":"Addis-Abeba","Finlande":"Helsinki","France":"Paris",
 "Gabon":"Libreville","Gambie":"Banjul","Géorgie":"Tbilissi","Ghana":"Accra","Grèce":"Athènes","Guatemala":"Guatemala",
 "Guinée":"Conakry","Guinée-Bissau":"Bissau","Guinée équatoriale":"Malabo","Haïti":"Port-au-Prince","Honduras":"Tegucigalpa",
 "Hongrie":"Budapest","Inde":"New Delhi","Indonésie":"Jakarta","Irak":"Bagdad","Iran":"Téhéran","Irlande":"Dublin",
 "Islande":"Reykjavik","Israël":"Jérusalem","Italie":"Rome","Jamaïque":"Kingston","Japon":"Tokyo","Jordanie":"Amman",
 "Kazakhstan":"Astana","Kenya":"Nairobi","Kirghizistan":"Bichkek","Koweït":"Koweït","Laos":"Vientiane","Lesotho":"Maseru",
 "Lettonie":"Riga","Liban":"Beyrouth","Liberia":"Monrovia","Libye":"Tripoli","Lituanie":"Vilnius","Luxembourg":"Luxembourg",
 "Macédoine du Nord":"Skopje","Madagascar":"Antananarivo","Malaisie":"Kuala Lumpur","Malawi":"Lilongwe","Mali":"Bamako",
 "Malte":"La Valette","Maroc":"Rabat","Maurice":"Port-Louis","Mauritanie":"Nouakchott","Mexique":"Mexico","Moldavie":"Chisinau",
 "Mongolie":"Oulan-Bator","Monténégro":"Podgorica","Mozambique":"Maputo","Namibie":"Windhoek","Népal":"Katmandou",
 "Nicaragua":"Managua","Niger":"Niamey","Nigeria":"Abuja","Norvège":"Oslo","Nouvelle-Zélande":"Wellington","Oman":"Mascate",
 "Ouganda":"Kampala","Ouzbékistan":"Tachkent","Pakistan":"Islamabad","Panama":"Panama","Paraguay":"Asuncion",
 "Pays-Bas":"Amsterdam","Pérou":"Lima","Philippines":"Manille","Pologne":"Varsovie","Portugal":"Lisbonne","Qatar":"Doha",
 "République centrafricaine":"Bangui","République démocratique du Congo":"Kinshasa","République dominicaine":"Saint-Domingue",
 "République tchèque":"Prague","Roumanie":"Bucarest","Royaume-Uni":"Londres","Russie":"Moscou","Rwanda":"Kigali",
 "Salvador":"San Salvador","Sénégal":"Dakar","Serbie":"Belgrade","Seychelles":"Victoria","Sierra Leone":"Freetown",
 "Singapour":"Singapour","Slovaquie":"Bratislava","Slovénie":"Ljubljana","Somalie":"Mogadiscio","Soudan":"Khartoum",
 "Soudan du Sud":"Djouba","Sri Lanka":"Sri Jayawardenapura","Suède":"Stockholm","Suisse":"Berne","Suriname":"Paramaribo",
 "Syrie":"Damas","Tadjikistan":"Douchanbé","Tanzanie":"Dodoma","Tchad":"N'Djamena","Thaïlande":"Bangkok","Togo":"Lomé",
 "Tunisie":"Tunis","Turkménistan":"Achgabat","Turquie":"Ankara","Ukraine":"Kyiv","Uruguay":"Montevideo","Venezuela":"Caracas",
 "Vietnam":"Hanoï","Yémen":"Sanaa","Zambie":"Lusaka","Zimbabwe":"Harare",
}
monnaies = {
 "France":"euro","Allemagne":"euro","Espagne":"euro","Italie":"euro","Portugal":"euro","Belgique":"euro",
 "Sénégal":"franc CFA","Mali":"franc CFA","Burkina Faso":"franc CFA","Bénin":"franc CFA","Togo":"franc CFA",
 "Niger":"franc CFA","Guinée-Bissau":"franc CFA","Ghana":"cedi","Nigeria":"naira","Maroc":"dirham",
 "Algérie":"dinar algérien","Tunisie":"dinar tunisien","Égypte":"livre égyptienne","États-Unis":"dollar",
 "Canada":"dollar canadien","Royaume-Uni":"livre sterling","Japon":"yen","Chine":"yuan","Inde":"roupie indienne",
 "Brésil":"réal","Russie":"rouble","Afrique du Sud":"rand","Kenya":"shilling kényan","Tanzanie":"shilling tanzanien",
 "Ouganda":"shilling ougandais","Éthiopie":"birr","Rwanda":"franc rwandais","Burundi":"franc burundais",
 "Gambie":"dalasi","Cap-Vert":"escudo","Mauritanie":"ouguiya","Madagascar":"ariary","Maurice":"roupie mauricienne",
 "Seychelles":"roupie seychelloise","Arabie saoudite":"riyal","Émirats arabes unis":"dirham","Qatar":"riyal qatari",
 "Turquie":"lire turque","Australie":"dollar australien","Mexique":"peso mexicain","Argentine":"peso argentin",
 "Suisse":"franc suisse","Suède":"couronne suédoise","Norvège":"couronne norvégienne","Danemark":"couronne danoise",
 "Pologne":"zloty","République tchèque":"couronne tchèque","Grèce":"euro","Pays-Bas":"euro","Autriche":"euro",
}
villes = {
 "Korhogo":"Côte d'Ivoire","Abidjan":"Côte d'Ivoire","Yamoussoukro":"Côte d'Ivoire","Bouaké":"Côte d'Ivoire",
 "San-Pédro":"Côte d'Ivoire","Man":"Côte d'Ivoire","Daloa":"Côte d'Ivoire","Gagnoa":"Côte d'Ivoire",
 "Dakar":"Sénégal","Thiès":"Sénégal","Touba":"Sénégal","Bamako":"Mali","Ségou":"Mali","Tombouctou":"Mali",
 "Ouagadougou":"Burkina Faso","Bobo-Dioulasso":"Burkina Faso","Niamey":"Niger","Zinder":"Niger",
 "Lomé":"Togo","Cotonou":"Bénin","Porto-Novo":"Bénin","Conakry":"Guinée","Accra":"Ghana","Kumasi":"Ghana",
 "Lagos":"Nigeria","Abuja":"Nigeria","Douala":"Cameroun","Yaoundé":"Cameroun","Libreville":"Gabon",
 "Kinshasa":"RDC","Brazzaville":"Congo","Nairobi":"Kenya","Mombasa":"Kenya","Addis-Abeba":"Éthiopie",
 "Kigali":"Rwanda","Bujumbura":"Burundi","Dar es Salaam":"Tanzanie","Zanzibar":"Tanzanie","Le Cap":"Afrique du Sud",
 "Johannesburg":"Afrique du Sud","Le Caire":"Égypte","Alexandrie":"Égypte","Casablanca":"Maroc","Marrakech":"Maroc",
 "Alger":"Algérie","Oran":"Algérie","Tunis":"Tunisie","Tripoli":"Libye","Khartoum":"Soudan","Djibouti":"Djibouti",
 "Antananarivo":"Madagascar","Port-Louis":"Maurice","Praia":"Cap-Vert","Banjul":"Gambie","Bissau":"Guinée-Bissau",
 "Monrovia":"Liberia","Freetown":"Sierra Leone","Lusaka":"Zambie","Harare":"Zimbabwe","Gaborone":"Botswana",
 "Windhoek":"Namibie","Maputo":"Mozambique","Luanda":"Angola","Kampala":"Ouganda","Mogadiscio":"Somalie",
 "Asmara":"Érythrée","Moroni":"Comores","Victoria":"Seychelles",
}

FEMME = re.compile(r"(?:^|[\s(])((?:République|Corée|Guinée|Afrique|Arabie|Nouvelle|Papouasie|"
                   r"Sainte|Saint|Trinité|Antigua|Bosnie|Herzégovine|Macédoine|Sri|Côte|Malaisie|"
                   r"Indonésie|Mongolie|Algérie|Tunisie|Mauritanie|Somalie|Namibie|Zambie|Tanzanie|"
                   r"Ouganda|Éthiopie|Érythrée|Libye|Syrie|Turquie|Russie|Ukraine|Biélorussie|"
                   r"Bulgarie|Roumanie|Serbie|Croatie|Slovénie|Slovaquie|Albanie|Estonie|Lettonie|"
                   r"Lituanie|Pologne|Islande|Irlande|France|Espagne|Italie|Grèce|Suisse|Suède|"
                   r"Norvège|Finlande|Autriche|Belgique|Hongrie|Moldavie|Géorgie|Arménie|Estonie|"
                   r"Malte|Chypre|Jordanie|Turkménistan|Ouzbékistan|Kirghizistan|Tadjikistan))")
MASC_EN_E = {"Mexique", "Mozambique", "Zimbabwe", "Cambodge", "Belize", "Suriname",
             "Monténégro", "Kosovo"}


def _fem(p):
    if p in MASC_EN_E:
        return False
    return bool(re.search(r"(?:ie|ue|ée|^Côte|^République|^Corée|^Guinée|^Afrique|^Arabie|"
                          r"^Nouvelle|^Papouasie|^Sainte|^Trinité|^Antigua|^Bosnie|^Macédoine|"
                          r"^Sri|^Malaisie|^Indonésie|^Mongolie|^Algérie|^Tunisie|^Mauritanie|"
                          r"^Somalie|^Namibie|^Zambie|^Tanzanie|^Ouganda|^Éthiopie|^Érythrée|"
                          r"^Libye|^Syrie|^Turquie|^Russie|^Ukraine|^Biélorussie|^Bulgarie|"
                          r"^Roumanie|^Serbie|^Croatie|^Slovénie|^Slovaquie|^Albanie|^Estonie|"
                          r"^Lettonie|^Lituanie|^Pologne|^Islande|^Irlande|^France|^Espagne|"
                          r"^Italie|^Grèce|^Suisse|^Suède|^Norvège|^Finlande|^Autriche|^Belgique|"
                          r"^Hongrie|^Moldavie|^Géorgie|^Arménie|^Malte|^Chypre|^Jordanie)$", p))


PLUR = {"États-Unis", "Pays-Bas", "Émirats arabes unis", "Comores", "Seychelles",
        "Philippines", "Maldives", "Bahamas", "Fidji", "Salomon", "Marshall"}


def _de(p):
    if p in PLUR:
        return "des " + p
    if p in ("Haïti", "Honduras", "Hongrie"):
        return "d'" + p
    if p.startswith(("Côte", "République")):
        return "de la " + p
    if p[0] in "AEIOUYÉÈÀÂÎÔÛ" or _fem(p):
        return "de " + ("l'" if p[0] in "AEIOUYÉÈÀÂÎÔÛ" else "la ") + p
    return "du " + p


lines = []
for p in pays:
    lines.append(f"Quelle est la capitale {_de(p)}")
for p in monnaies:
    lines.append(f"Quelle est la monnaie {_de(p)}")
for v in villes:
    lines += [f"Dans quel pays se trouve {v}", f"Où se trouve la ville de {v}"]

BLOCS = [
"""Qu'est-ce que l'oxygène
Qu'est-ce que l'azote
Qu'est-ce qu'une molécule
Qu'est-ce qu'un ion
Qu'est-ce qu'un acide
Qu'est-ce qu'une base en chimie
Qu'est-ce que le pH
Qu'est-ce que la rouille
Qu'est-ce que la fermentation
Qu'est-ce que la combustion
Qu'est-ce que le cerveau
Qu'est-ce que le système nerveux
Qu'est-ce que le système digestif
Quel est le rôle du foie
Quel est le rôle des reins
Quel est le rôle de l'estomac
Qu'est-ce que le sang
Quel est le rôle des globules rouges
Quel est le rôle des globules blancs
Quel est le rôle des plaquettes
Combien de litres de sang a un adulte
Quel est le muscle le plus puissant du corps
Quel est le plus petit os du corps humain
Quel est le plus long os du corps humain
Combien de muscles a le corps humain
Combien de temps vit un globule rouge
Qu'est-ce que le système immunitaire
Qu'est-ce qu'un anticorps
Qu'est-ce que la fièvre
Quelle est la température normale du corps humain
Combien de fois bat le cœur par minute
Qu'est-ce que la respiration
Combien de neurones a le cerveau humain
Qu'est-ce que la mémoire
Qu'est-ce que le sommeil paradoxal
Qu'est-ce que le rhume
Qu'est-ce que la grippe
Qu'est-ce qu'une bactérie
Qu'est-ce qu'un virus
Qu'est-ce qu'un champignon
Qu'est-ce qu'un antibiotique
Pourquoi les antibiotiques ne soignent pas la grippe
Qu'est-ce qu'un vaccin et comment il agit
Qu'est-ce que la fermentation du manioc
Qu'est-ce que le gluten
Qu'est-ce que le cholestérol
Qu'est-ce que le sucre
Qu'est-ce que le sel et son rôle
Qu'est-ce que les protéines
Qu'est-ce que les glucides
Qu'est-ce que les lipides
Qu'est-ce que les fibres alimentaires
Qu'est-ce que le fer dans l'alimentation
Qu'est-ce que le calcium
Qu'est-ce que la vitamine C
Qu'est-ce que la vitamine A
Qu'est-ce que la vitamine D
Qu'est-ce qu'une carence alimentaire
Qu'est-ce que la malnutrition""",
"""Qui a inventé l'imprimerie
Qui a inventé le téléphone
Qui a inventé l'ampoule électrique
Qui a inventé l'automobile
Qui a inventé l'avion
Qui a inventé la radio
Qui a inventé la télévision
Qui a inventé l'ordinateur
Qui a inventé le World Wide Web
Qui a inventé l'email
Qui a inventé le stylo à bille
Qui a inventé le vaccin
Qui a découvert la pénicilline
Qui a découvert l'électricité
Qui a fait le premier tour du monde
Qui était Cléopâtre
Qui était Jules César
Qui était Charlemagne
Qui était Christophe Colomb
Qui était Léonard de Vinci
Qui était Galilée
Qui était Newton
Qui était Einstein
Qui était Marie Curie
Qui était Louis Pasteur
Qui était Gandhi
Qui était Martin Luther King
Qui était Rosa Parks
Qui était Che Guevara
Qui était Mao Zedong
Qui était Kennedy
Qui était De Gaulle
Qui était Kwame Nkrumah au Ghana
Qui était Sékou Touré
Qui était Houphouët-Boigny en Côte d'Ivoire
Qui était Mobutu
Qui était Haïlé Sélassié
Qui était Jomo Kenyatta
Qui était Julius Nyerere
Quand l'Afrique du Sud a-t-elle eu la fin de l'apartheid
Quand a eu lieu la révolution française
Quand a eu lieu la révolution industrielle
Quand a eu lieu la chute de l'URSS
Quand a eu lieu la guerre froide
Quand a eu lieu le génocide rwandais
Quand l'esclavage a-t-il été aboli en France
Quand l'esclavage a-t-il été aboli aux États-Unis
Quand l'homme est-il allé dans l'espace
Qui est la première femme dans l'espace
Quand a eu lieu Tchernobyl
Quand a eu lieu le 11 septembre
Quand a été créée l'ONU
Quand a eu lieu la bataille de Waterloo
Quand l'Égypte a-t-elle été indépendante
Quand l'Inde a-t-elle été indépendante
Quand le Ghana a-t-il été indépendant
Quand le Sénégal a-t-il été indépendant
Quand le Mali a-t-il été indépendant
Quand le Burkina Faso a-t-il été indépendant
Quand le Nigeria a-t-il été indépendant
Quand le Cameroun a-t-il été indépendant
Quand la RDC a-t-elle été indépendante
Quand l'Algérie a-t-elle été indépendante
Quand le Maroc a-t-il été indépendant
Quand la Tunisie a-t-elle été indépendante
Quand la Guinée a-t-elle été indépendante
Quand le Togo a-t-il été indépendant
Quand le Bénin a-t-il été indépendant
Quand le Niger a-t-il été indépendant
Quand le Tchad a-t-il été indépendant
Quand le Gabon a-t-il été indépendant
Quand le Congo a-t-il été indépendant""",
"""Qui a peint Guernica
Qui a peint les Tournesols
Qui a peint le plafond de la chapelle Sixtine
Qui a composé la Cinquième symphonie
Qui a composé les Quatre Saisons
Qui a composé la Neuvième symphonie avec l'Ode à la joie
Qu'est-ce que le jazz
Qu'est-ce que le blues
Qu'est-ce que le hip-hop
Qu'est-ce que le rap
Qu'est-ce que la salsa
Qu'est-ce que le makossa
Qu'est-ce que le highlife
Qu'est-ce que le mbalax
Qui est Youssou N'Dour
Qui est Fally Ipupa
Qui est Davido
Qui est Burna Boy
Qui est Wizkid
Qui est Angélique Kidjo
Qui est Miriam Makeba
Qui est Alpha Blondy
Qui est Aïcha Koné
Qui est Meiway
Qui est Serge Beynaud
Qui est DJ Mix Premier
Quel est le film le plus vu de l'histoire
Qui a réalisé Titanic
Qui a réalisé le Parrain
Qu'est-ce que Nollywood
Qu'est-ce que la télénovela
Qu'est-ce que le prix Nobel
Qui a reçu le prix Nobel de littérature africain
Qui a reçu le prix Nobel de la paix africain
Qu'est-ce que le prix Goncourt
Qu'est-ce que l'Académie française""",
"""Combien de joueurs dans une équipe de rugby
Combien de temps dure un match de basket
Combien de temps dure un match de handball
Combien de trous dans un parcours de golf
Combien de joueurs dans une équipe de volley
Combien de sets pour gagner un match de tennis
Qu'est-ce que la Coupe du monde de football
Quel pays a gagné le plus de Coupes du monde
Qui a gagné la Coupe du monde 2022
Qui a gagné la CAN 2024
Qui a gagné la CAN 2022
Quelle est la CAN
Combien de fois le Cameroun a gagné la CAN
Combien de fois le Ghana a gagné la CAN
Qu'est-ce que les Jeux olympiques
Où ont eu lieu les JO 2024
Qui est Usain Bolt
Qui est Eliud Kipchoge
Qui est Serena Williams
Qui est Roger Federer
Qui est Rafael Nadal
Qui est Michael Jordan
Qui est LeBron James
Qui est Pelé
Qui est Diego Maradona
Qui est Kylian Mbappé
Qui est Samuel Eto'o
Qui est George Weah
Qu'est-ce que le hors-jeu au football
Combien de temps dure un marathon
Qu'est-ce que le VAR
Quel est le sport le plus pratiqué en Côte d'Ivoire
Qu'est-ce que le décathlon""",
"""Quelle est la danse traditionnelle ivoirienne la plus connue
Qu'est-ce que le ziglibithy
Qu'est-ce que le pagne baoulé
Qu'est-ce que le kita
Qu'est-ce que la dot en Côte d'Ivoire
Qu'est-ce que la fête du dipri
Qu'est-ce que la fête de l'abissa
Qu'est-ce que le poro
Qu'est-ce que le balafon
Qu'est-ce que le djembe
Qu'est-ce que la kora
Qu'est-ce qu'un griot
Qu'est-ce que l'attiéké et son origine
Qu'est-ce que le Festival des masques de Korhogo
Qu'est-ce que la Fête des masques de Man
Quelle est la plus grande université de Côte d'Ivoire
Qu'est-ce que le baccalauréat
Quelle est la langue officielle de la Côte d'Ivoire
Combien d'ethnies en Côte d'Ivoire
Quels sont les grands groupes ethniques ivoiriens
Qu'est-ce que le royaume d'Abron
Quelle est l'histoire de Bondoukou
Qu'est-ce que le tissu wax
Qu'est-ce que la conférence nationale de 1990 en Côte d'Ivoire
Quand la Côte d'Ivoire a-t-elle connu une crise politique
Qui est Laurent Gbagbo
Qui est Alassane Ouattara
Qui est Henri Konan Bédié
Qui est Charles Konan Banny""",
"""Comment obtenir un extrait de naissance en Côte d'Ivoire
Comment obtenir une carte nationale d'identité
Qu'est-ce que l'ONECI
Qu'est-ce que le permis de conduire
Comment ouvrir un compte bancaire
Qu'est-ce qu'un compte mobile money
Comment créer une adresse email
Comment reconnaître une arnaque en ligne
Comment demander un visa pour la France
Qu'est-ce qu'un passeport CEDEAP
Comment voter en Côte d'Ivoire
Qu'est-ce que la CEI
Comment porter plainte
Qu'est-ce qu'un contrat de travail
Qu'est-ce que le SMIG
Quels sont les droits d'un employé
Comment calculer un salaire net
Comment économiser pour un projet
Comment négocier un salaire
Qu'est-ce que la tontine
Comment créer un CV sans expérience
Comment se préparer à un entretien d'embauche
Comment se présenter en 2 minutes
Comment éviter les fautes d'orthographe
Comment faire une dissertation
Comment réviser un examen en une semaine
Comment apprendre par cœur efficacement
Comment gérer son temps
Qu'est-ce que la méthode Pomodoro
Comment faire un budget mensuel
Comment réduire sa facture d'électricité
Comment entretenir une moto
Comment entretenir un climatiseur
Comment installer des panneaux solaires""",
"""Qu'est-ce que l'islam
Quels sont les cinq piliers de l'islam
Qu'est-ce que le ramadan
Qu'est-ce que le christianisme
Quels sont les grands courants du christianisme
Qu'est-ce que le judaïsme
Qu'est-ce que le bouddhisme
Qu'est-ce que l'hindouisme
Qu'est-ce que le vaudou
Qu'est-ce que l'animisme
Qu'est-ce que le syncrétisme
Qu'est-ce que l'athéisme
Qu'est-ce que l'agnosticisme
Qu'est-ce que la liberté d'expression
Qu'est-ce que la tolérance
Qu'est-ce que le libre arbitre
Qu'est-ce que la vérité
Qu'est-ce que le doute
Qu'est-ce que le sens de la vie
Qu'est-ce que l'éthique
Qu'est-ce que la solidarité
Qu'est-ce que le développement personnel""",
"""Qu'est-ce que ChatGPT
Qu'est-ce qu'un modèle de langage
Qu'est-ce que l'apprentissage supervisé
Qu'est-ce que l'apprentissage non supervisé
Qu'est-ce que l'apprentissage par renforcement
Qu'est-ce que le deep learning
Qu'est-ce qu'un GPU
Qu'est-ce que l'overfitting
Qu'est-ce qu'un jeu de données
Qu'est-ce que la fonction d'activation
Qu'est-ce qu'une fonction de perte
Qu'est-ce que la rétropropagation
Qu'est-ce qu'une époque en entraînement
Qu'est-ce que le biais en IA
Qu'est-ce que le prompt
Qu'est-ce que la vision par ordinateur
Qu'est-ce que la reconnaissance vocale
Qu'est-ce qu'un chatbot
Qu'est-ce que le RGPD
Qu'est-ce que le deepfake
Qu'est-ce que l'informatique quantique
Qu'est-ce que la cybersécurité
Qu'est-ce que la 2FA
Qu'est-ce que le Bluetooth
Qu'est-ce qu'un cookie
Qu'est-ce qu'un VPN
Qu'est-ce que le DNS
Qu'est-ce qu'une URL
Qu'est-ce qu'un serveur web
Qu'est-ce que le HTTP
Qu'est-ce que le JSON
Qu'est-ce qu'une API
Qu'est-ce que TensorFlow
Qu'est-ce que PyTorch
Qu'est-ce que SQL
Qu'est-ce que Linux
Qu'est-ce que Git
Qu'est-ce qu'un bug
Qu'est-ce que la programmation
Qu'est-ce qu'une variable en programmation
Qu'est-ce qu'une boucle en programmation
Qu'est-ce qu'une fonction en programmation
Qu'est-ce qu'une classe en programmation
Qu'est-ce que l'internet des objets
Qu'est-ce qu'un smartphone
Quelle est la différence entre SSD et disque dur
Combien d'octets dans un gigaoctet""",
"""Qu'est-ce que le stress
Comment gérer une dispute
Comment aider un ami en difficulté
Comment prendre une décision difficile
Comment dire non sans blesser
Comment pardonner
Qu'est-ce que l'échec
Qu'est-ce que la confiance en soi
Comment développer la confiance en soi
Qu'est-ce que la dépression
Quand consulter un médecin pour la santé mentale
Qu'est-ce que l'anxiété
Comment respirer pour se calmer en cas de panique
Qu'est-ce que la jalousie
Comment communiquer dans un couple
Comment élever un enfant avec bienveillance
Qu'est-ce que le harcèlement
Que faire en cas de harcèlement scolaire""",
"""Que veut dire coupé-décalé
Que veut dire c'est comment
Que veut dire on dit quoi
Que veut dire tourner
Que veut dire l'or noir
Que veut dire la mondialisation
Que veut dire l'apartheid
Combien de temps faut-il pour apprendre une langue
Combien de temps dure la cuisson du riz
Quel est le meilleur moment pour semer
Qu'est-ce que la photosynthèse pour les enfants
Qu'est-ce que l'eau
Qu'est-ce que le vent
Qu'est-ce que les nuages
Qu'est-ce que la pluie
Qu'est-ce qu'un orage
Qu'est-ce qu'un cyclone
Qu'est-ce que la sécheresse
Qu'est-ce que l'érosion
Qu'est-ce que l'énergie éolienne
Qu'est-ce que l'énergie hydraulique
Qu'est-ce que le biogaz
Qu'est-ce que le sol
Qu'est-ce que l'humus
Qu'est-ce que l'irrigation goutte à goutte
Qu'est-ce que la jachère
Qu'est-ce que l'agroforesterie
Qu'est-ce que la culture du cacao
Qu'est-ce que la culture du café
Qu'est-ce que la culture de l'anacarde
Qu'est-ce que la culture de l'hévéa
Qu'est-ce que la culture du coton
Qu'est-ce que la culture de l'igname
Qu'est-ce que la culture du riz irrigué
Qu'est-ce que l'élevage de poulets de chair
Qu'est-ce que l'élevage de porcs
Qu'est-ce que la pisciculture
Qu'est-ce que l'apiculture
Qu'est-ce que la transformation du manioc""",
]

for bloc in BLOCS:
    lines += [l.strip() for l in bloc.splitlines() if l.strip()]

out, seen = [], set()
for l in lines:
    l = re.sub(r"\s+", " ", l).strip()
    k = l.lower().strip(" ?.!…")
    if l and k not in seen:
        seen.add(k)
        out.append(l)

header = ("# PROGRAMME D'ÉTUDE DE L'IA — une question par ligne\n"
          "# L'entraîneur va chercher la réponse en ligne et la mémorise.\n")
open("data/curriculum.txt", "w", encoding="utf-8").write(header + "\n".join(out) + "\n")
print(f"{len(out)} questions programmées "
      f"({len(pays)} capitales, {len(monnaies)} monnaies, {len(villes)} villes)")
