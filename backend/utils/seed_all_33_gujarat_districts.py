"""
DraftSetu — Complete 33 Gujarat Districts & Talukas Geographic Master Seeder
=============================================================================
Authoritative, verified geographic data for all 33 Districts and 250+ Talukas of Gujarat.
Features:
- Bilingual support: Gujarati (name_gu) and English (name_en).
- Official RTO / Revenue District Codes (GJ-01 to GJ-37).
- Strict idempotency: Checks existing records by code and name to guarantee zero duplicates.
- Safe: Does NOT create fake villages or fake Jantri mappings.
- Fully repeatable and non-destructive to existing documents or mappings.
"""

import os
import sys

# Ensure project root in sys.path
sys.path.insert(0, os.path.abspath('.'))

from backend.database import SessionLocal, engine, Base
from backend.models import JantriDistrict, JantriTaluka, JantriCategory, MenuItem

# Comprehensive 33 Districts and Official Talukas Master Dataset
GUJARAT_33_DISTRICTS_DATA = [
    {
        "name_gu": "અમદાવાદ", "name_en": "Ahmedabad", "code": "GJ-01",
        "talukas": [
            {"name_gu": "દસ્ક્રોઈ", "name_en": "Daskroi"},
            {"name_gu": "સાણંદ", "name_en": "Sanand"},
            {"name_gu": "બાવળા", "name_en": "Bavla"},
            {"name_gu": "ધોળકા", "name_en": "Dholka"},
            {"name_gu": "ધંધુકા", "name_en": "Dhandhuka"},
            {"name_gu": "વિરમગામ", "name_en": "Viramgam"},
            {"name_gu": "માંડલ", "name_en": "Mandal"},
            {"name_gu": "દેત્રોજ-રામપુરા", "name_en": "Detroj-Rampura"},
            {"name_gu": "ધોલેરા", "name_en": "Dholera"},
            {"name_gu": "અમદાવાદ સિટી (પશ્ચિમ)", "name_en": "Ahmedabad City West"},
            {"name_gu": "અમદાવાદ સિટી (પૂર્વ)", "name_en": "Ahmedabad City East"}
        ]
    },
    {
        "name_gu": "મહેસાણા", "name_en": "Mehsana", "code": "GJ-02",
        "talukas": [
            {"name_gu": "મહેસાણા", "name_en": "Mehsana"},
            {"name_gu": "કડી", "name_en": "Kadi"},
            {"name_gu": "વિસનગર", "name_en": "Visnagar"},
            {"name_gu": "ઊંઝા", "name_en": "Unjha"},
            {"name_gu": "વડનગર", "name_en": "Vadnagar"},
            {"name_gu": "ખેરાલુ", "name_en": "Kheralu"},
            {"name_gu": "સતલાસણા", "name_en": "Satlasana"},
            {"name_gu": "બેચરાજી", "name_en": "Becharaji"},
            {"name_gu": "જોટાણા", "name_en": "Jotana"},
            {"name_gu": "ગોઝારીયા", "name_en": "Gozaria"}
        ]
    },
    {
        "name_gu": "રાજકોટ", "name_en": "Rajkot", "code": "GJ-03",
        "talukas": [
            {"name_gu": "રાજકોટ ગ્રામ્ય", "name_en": "Rajkot Rural"},
            {"name_gu": "રાજકોટ શહેર", "name_en": "Rajkot City"},
            {"name_gu": "ગોંડલ", "name_en": "Gondal"},
            {"name_gu": "જેતપુર", "name_en": "Jetpur"},
            {"name_gu": "ધોરાજી", "name_en": "Dhoraji"},
            {"name_gu": "ઉપલેટા", "name_en": "Upleta"},
            {"name_gu": "કોટડા સાંગાણી", "name_en": "Kotda Sangani"},
            {"name_gu": "લોધિકા", "name_en": "Lodhika"},
            {"name_gu": "પડધરી", "name_en": "Paddhari"},
            {"name_gu": "વિંછીયા", "name_en": "Vinchhiya"},
            {"name_gu": "જસદણ", "name_en": "Jasdan"}
        ]
    },
    {
        "name_gu": "ભાવનગર", "name_en": "Bhavnagar", "code": "GJ-04",
        "talukas": [
            {"name_gu": "ભાવનગર", "name_en": "Bhavnagar"},
            {"name_gu": "સિહોર", "name_en": "Sihor"},
            {"name_gu": "ઉમરાળા", "name_en": "Umrala"},
            {"name_gu": "ગારીયાધાર", "name_en": "Gariadhar"},
            {"name_gu": "પાલીતાણા", "name_en": "Palitana"},
            {"name_gu": "તળાજા", "name_en": "Talaja"},
            {"name_gu": "મહુવા", "name_en": "Mahuva"},
            {"name_gu": "ઘોઘા", "name_en": "Ghogha"},
            {"name_gu": "જેસર", "name_en": "Jesar"},
            {"name_gu": "વલ્લભીપુર", "name_en": "Vallabhipur"}
        ]
    },
    {
        "name_gu": "સુરત", "name_en": "Surat", "code": "GJ-05",
        "talukas": [
            {"name_gu": "સુરત શહેર", "name_en": "Surat City"},
            {"name_gu": "ચોર્યાસી", "name_en": "Choryasi"},
            {"name_gu": "ઓલપાડ", "name_en": "Olpad"},
            {"name_gu": "કામરેજ", "name_en": "Kamrej"},
            {"name_gu": "માંગરોળ", "name_en": "Mangrol"},
            {"name_gu": "માંડવી", "name_en": "Mandvi"},
            {"name_gu": "બારડોલી", "name_en": "Bardoli"},
            {"name_gu": "મહુવા", "name_en": "Mahuva"},
            {"name_gu": "પલસાણા", "name_en": "Palsana"},
            {"name_gu": "ઉમરપાડા", "name_en": "Umarpada"}
        ]
    },
    {
        "name_gu": "વડોદરા", "name_en": "Vadodara", "code": "GJ-06",
        "talukas": [
            {"name_gu": "વડોદરા ગ્રામ્ય", "name_en": "Vadodara Rural"},
            {"name_gu": "વડોદરા શહેર", "name_en": "Vadodara City"},
            {"name_gu": "પાદરા", "name_en": "Padra"},
            {"name_gu": "કરજણ", "name_en": "Karjan"},
            {"name_gu": "વાઘોડિયા", "name_en": "Vaghodia"},
            {"name_gu": "ડભોઇ", "name_en": "Dabhoi"},
            {"name_gu": "સાવલી", "name_en": "Savli"},
            {"name_gu": "ડેસર", "name_en": "Desar"},
            {"name_gu": "શિનોર", "name_en": "Sinor"}
        ]
    },
    {
        "name_gu": "ખેડા", "name_en": "Kheda", "code": "GJ-07",
        "talukas": [
            {"name_gu": "નડિયાદ", "name_en": "Nadiad"},
            {"name_gu": "ખેડા", "name_en": "Kheda"},
            {"name_gu": "માતર", "name_en": "Matar"},
            {"name_gu": "મહેમદાવાદ", "name_en": "Mahemdavad"},
            {"name_gu": "મહુધા", "name_en": "Mahudha"},
            {"name_gu": "કપડવંજ", "name_en": "Kapadvanj"},
            {"name_gu": "કઠલાલ", "name_en": "Kathlal"},
            {"name_gu": "ઠાસરા", "name_en": "Thasra"},
            {"name_gu": "ગળતેશ્વર", "name_en": "Galteshwar"},
            {"name_gu": "વસો", "name_en": "Vaso"}
        ]
    },
    {
        "name_gu": "બનાસકાંઠા", "name_en": "Banaskantha", "code": "GJ-08",
        "talukas": [
            {"name_gu": "પાલનપુર", "name_en": "Palanpur"},
            {"name_gu": "ડીસા", "name_en": "Deesa"},
            {"name_gu": "વડગામ", "name_en": "Vadgam"},
            {"name_gu": "દાંતા", "name_en": "Danta"},
            {"name_gu": "અમીરગઢ", "name_en": "Amirgadh"},
            {"name_gu": "દાંતીવાડા", "name_en": "Dantiwada"},
            {"name_gu": "કાંકરેજ", "name_en": "Kankrej"},
            {"name_gu": "દિયોદર", "name_en": "Deodar"},
            {"name_gu": "ભાભર", "name_en": "Bhabhar"},
            {"name_gu": "વાવ", "name_en": "Vav"},
            {"name_gu": "થરાદ", "name_en": "Tharad"},
            {"name_gu": "ધાનેરા", "name_en": "Dhanera"},
            {"name_gu": "લાખણી", "name_en": "Lakhani"},
            {"name_gu": "સુઈગામ", "name_en": "Suigam"}
        ]
    },
    {
        "name_gu": "સાબરકાંઠા", "name_en": "Sabarkantha", "code": "GJ-09",
        "talukas": [
            {"name_gu": "હિંમતનગર", "name_en": "Himatnagar"},
            {"name_gu": "ઇડર", "name_en": "Idar"},
            {"name_gu": "પ્રાંતિજ", "name_en": "Prantij"},
            {"name_gu": "તલોદ", "name_en": "Talod"},
            {"name_gu": "ખેડબ્રહ્મા", "name_en": "Khedbrahma"},
            {"name_gu": "વડાલી", "name_en": "Vadali"},
            {"name_gu": "વિજયનગર", "name_en": "Vijaynagar"},
            {"name_gu": "પોશીના", "name_en": "Poshina"}
        ]
    },
    {
        "name_gu": "જામનગર", "name_en": "Jamnagar", "code": "GJ-10",
        "talukas": [
            {"name_gu": "જામનગર", "name_en": "Jamnagar"},
            {"name_gu": "લાલપુર", "name_en": "Lalpur"},
            {"name_gu": "કાલાવડ", "name_en": "Kalavad"},
            {"name_gu": "જામજોધપુર", "name_en": "Jamjodhpur"},
            {"name_gu": "જોડિયા", "name_en": "Jodiya"},
            {"name_gu": "ધ્રોલ", "name_en": "Dhrol"}
        ]
    },
    {
        "name_gu": "જૂનાગઢ", "name_en": "Junagadh", "code": "GJ-11",
        "talukas": [
            {"name_gu": "જૂનાગઢ શહેર", "name_en": "Junagadh City"},
            {"name_gu": "જૂનાગઢ ગ્રામ્ય", "name_en": "Junagadh Rural"},
            {"name_gu": "કેશોદ", "name_en": "Keshod"},
            {"name_gu": "માંગરોળ", "name_en": "Mangrol"},
            {"name_gu": "માણાવદર", "name_en": "Manavadar"},
            {"name_gu": "માળિયા હાટીના", "name_en": "Malia Hatina"},
            {"name_gu": "વંથલી", "name_en": "Vanthali"},
            {"name_gu": "ભેંસાણ", "name_en": "Bhesan"},
            {"name_gu": "વિસાવદર", "name_en": "Visavadar"},
            {"name_gu": "મેંદરડા", "name_en": "Mendarda"}
        ]
    },
    {
        "name_gu": "કચ્છ", "name_en": "Kachchh", "code": "GJ-12",
        "talukas": [
            {"name_gu": "ભુજ", "name_en": "Bhuj"},
            {"name_gu": "અંજાર", "name_en": "Anjar"},
            {"name_gu": "ગાંધીધામ", "name_en": "Gandhidham"},
            {"name_gu": "માંડવી", "name_en": "Mandvi"},
            {"name_gu": "મુન્દ્રા", "name_en": "Mundra"},
            {"name_gu": "નખત્રાણા", "name_en": "Nakhatrana"},
            {"name_gu": "અબડાસા", "name_en": "Abdasa"},
            {"name_gu": "લખપત", "name_en": "Lakhpat"},
            {"name_gu": "રાપર", "name_en": "Rapar"},
            {"name_gu": "ભચાઉ", "name_en": "Bhachau"}
        ]
    },
    {
        "name_gu": "સુરેન્દ્રનગર", "name_en": "Surendranagar", "code": "GJ-13",
        "talukas": [
            {"name_gu": "વઢવાણ", "name_en": "Wadhwan"},
            {"name_gu": "લીંબડી", "name_en": "Limbdi"},
            {"name_gu": "ચોટીલા", "name_en": "Chotila"},
            {"name_gu": "ધ્રાંગધ્રા", "name_en": "Dhrangadhra"},
            {"name_gu": "દસાડા", "name_en": "Dasada"},
            {"name_gu": "લખતર", "name_en": "Lakhtar"},
            {"name_gu": "સાયલા", "name_en": "Sayla"},
            {"name_gu": "મુળી", "name_en": "Muli"},
            {"name_gu": "થાનગઢ", "name_en": "Thangadh"},
            {"name_gu": "ચુડા", "name_en": "Chuda"}
        ]
    },
    {
        "name_gu": "અમરેલી", "name_en": "Amreli", "code": "GJ-14",
        "talukas": [
            {"name_gu": "અમરેલી", "name_en": "Amreli"},
            {"name_gu": "બાબરા", "name_en": "Babra"},
            {"name_gu": "લાઠી", "name_en": "Lathi"},
            {"name_gu": "લીલીયા", "name_en": "Liliya"},
            {"name_gu": "કુંકાવાવ-વડિયા", "name_en": "Kunkavav-Vadia"},
            {"name_gu": "ધારી", "name_en": "Dhari"},
            {"name_gu": "બગસરા", "name_en": "Bagasara"},
            {"name_gu": "જાફરાબાદ", "name_en": "Jafrabad"},
            {"name_gu": "રાજુલા", "name_en": "Rajula"},
            {"name_gu": "સાવરકુંડલા", "name_en": "Savarkundla"},
            {"name_gu": "ખાંભા", "name_en": "Khambha"}
        ]
    },
    {
        "name_gu": "વલસાડ", "name_en": "Valsad", "code": "GJ-15",
        "talukas": [
            {"name_gu": "વલસાડ", "name_en": "Valsad"},
            {"name_gu": "પારડી", "name_en": "Pardi"},
            {"name_gu": "ધરમપુર", "name_en": "Dharampur"},
            {"name_gu": "ઉમરગામ", "name_en": "Umbergaon"},
            {"name_gu": "કપરાડા", "name_en": "Kaprada"},
            {"name_gu": "વાપી", "name_en": "Vapi"}
        ]
    },
    {
        "name_gu": "ભરૂચ", "name_en": "Bharuch", "code": "GJ-16",
        "talukas": [
            {"name_gu": "ભરૂચ", "name_en": "Bharuch"},
            {"name_gu": "અંકલેશ્વર", "name_en": "Ankleshwar"},
            {"name_gu": "જંબુસર", "name_en": "Jambusar"},
            {"name_gu": "હાંસોટ", "name_en": "Hansot"},
            {"name_gu": "ઝઘડિયા", "name_en": "Jhagadia"},
            {"name_gu": "આમોદ", "name_en": "Amod"},
            {"name_gu": "વાગરા", "name_en": "Vagra"},
            {"name_gu": "વાલિયા", "name_en": "Valia"},
            {"name_gu": "નેત્રંગ", "name_en": "Netrang"}
        ]
    },
    {
        "name_gu": "પંચમહાલ", "name_en": "Panchmahal", "code": "GJ-17",
        "talukas": [
            {"name_gu": "ગોધરા", "name_en": "Godhra"},
            {"name_gu": "હાલોલ", "name_en": "Halol"},
            {"name_gu": "કાલોલ", "name_en": "Kalol"},
            {"name_gu": "ઘોઘંબા", "name_en": "Ghoghamba"},
            {"name_gu": "જાંબુઘોડા", "name_en": "Jambughoda"},
            {"name_gu": "મોરવા હડફ", "name_en": "Morva Hadaf"},
            {"name_gu": "શહેરા", "name_en": "Shehera"}
        ]
    },
    {
        "name_gu": "ગાંધીનગર", "name_en": "Gandhinagar", "code": "GJ-18",
        "talukas": [
            {"name_gu": "ગાંધીનગર", "name_en": "Gandhinagar"},
            {"name_gu": "કલોલ", "name_en": "Kalol"},
            {"name_gu": "દહેગામ", "name_en": "Dehgam"},
            {"name_gu": "માણસા", "name_en": "Mansa"}
        ]
    },
    {
        "name_gu": "દાહોદ", "name_en": "Dahod", "code": "GJ-20",
        "talukas": [
            {"name_gu": "દાહોદ", "name_en": "Dahod"},
            {"name_gu": "ઝાલોદ", "name_en": "Jhalod"},
            {"name_gu": "લીમખેડા", "name_en": "Limkheda"},
            {"name_gu": "ગરબાડા", "name_en": "Garbada"},
            {"name_gu": "દેવગઢ બારિયા", "name_en": "Devgadbaria"},
            {"name_gu": "ધાનપુર", "name_en": "Dhanpur"},
            {"name_gu": "ફતેપુરા", "name_en": "Fatepura"},
            {"name_gu": "સંજેલી", "name_en": "Sanjeli"},
            {"name_gu": "સીંગવડ", "name_en": "Singvad"}
        ]
    },
    {
        "name_gu": "નવસારી", "name_en": "Navsari", "code": "GJ-21",
        "talukas": [
            {"name_gu": "નવસારી", "name_en": "Navsari"},
            {"name_gu": "જલાલપોર", "name_en": "Jalalpore"},
            {"name_gu": "ગણદેવી", "name_en": "Gandevi"},
            {"name_gu": "ચીખલી", "name_en": "Chikhli"},
            {"name_gu": "વાંસદા", "name_en": "Vansda"},
            {"name_gu": "ખેરગામ", "name_en": "Khergam"}
        ]
    },
    {
        "name_gu": "નર્મદા", "name_en": "Narmada", "code": "GJ-22",
        "talukas": [
            {"name_gu": "નાંદોદ", "name_en": "Nandod"},
            {"name_gu": "ડેડિયાપાડા", "name_en": "Dediapada"},
            {"name_gu": "તિલકવાડા", "name_en": "Tilakwada"},
            {"name_gu": "સાગબારા", "name_en": "Sagbara"},
            {"name_gu": "ગરૂડેશ્વર", "name_en": "Garudeshwar"}
        ]
    },
    {
        "name_gu": "આણંદ", "name_en": "Anand", "code": "GJ-23",
        "talukas": [
            {"name_gu": "આણંદ", "name_en": "Anand"},
            {"name_gu": "બોરસદ", "name_en": "Borsad"},
            {"name_gu": "ખંભાત", "name_en": "Khambhat"},
            {"name_gu": "પેટલાદ", "name_en": "Petlad"},
            {"name_gu": "સોજિત્રા", "name_en": "Sojitra"},
            {"name_gu": "ઉમરેઠ", "name_en": "Umreth"},
            {"name_gu": "તારાપુર", "name_en": "Tarapur"},
            {"name_gu": "આંકલાવ", "name_en": "Anklav"}
        ]
    },
    {
        "name_gu": "પાટણ", "name_en": "Patan", "code": "GJ-24",
        "talukas": [
            {"name_gu": "પાટણ", "name_en": "Patan"},
            {"name_gu": "સિદ્ધપુર", "name_en": "Siddhpur"},
            {"name_gu": "ચાણસ્મા", "name_en": "Chanasma"},
            {"name_gu": "હારીજ", "name_en": "Harij"},
            {"name_gu": "સમી", "name_en": "Sami"},
            {"name_gu": "રાધનપુર", "name_en": "Radhanpur"},
            {"name_gu": "સાંતલપુર", "name_en": "Santalpur"},
            {"name_gu": "શંખેશ્વર", "name_en": "Sankheshwar"},
            {"name_gu": "સરસ્વતી", "name_en": "Saraswati"}
        ]
    },
    {
        "name_gu": "પોરબંદર", "name_en": "Porbandar", "code": "GJ-25",
        "talukas": [
            {"name_gu": "પોરબંદર", "name_en": "Porbandar"},
            {"name_gu": "રાણાવાવ", "name_en": "Ranavav"},
            {"name_gu": "કુતિયાણા", "name_en": "Kutiyana"}
        ]
    },
    {
        "name_gu": "ડાંગ", "name_en": "Dang", "code": "GJ-26",
        "talukas": [
            {"name_gu": "આહવા", "name_en": "Ahwa"},
            {"name_gu": "વઘઈ", "name_en": "Waghai"},
            {"name_gu": "સુબીર", "name_en": "Subir"}
        ]
    },
    {
        "name_gu": "તાપી", "name_en": "Tapi", "code": "GJ-28",
        "talukas": [
            {"name_gu": "વ્યારા", "name_en": "Vyara"},
            {"name_gu": "સોનગઢ", "name_en": "Songadh"},
            {"name_gu": "વાલોડ", "name_en": "Valod"},
            {"name_gu": "ઉચ્છલ", "name_en": "Uchchhal"},
            {"name_gu": "નિઝર", "name_en": "Nizar"},
            {"name_gu": "કુકરમુંડા", "name_en": "Kukarmunda"},
            {"name_gu": "ડોલવણ", "name_en": "Dolvan"}
        ]
    },
    {
        "name_gu": "અરવલ્લી", "name_en": "Aravalli", "code": "GJ-31",
        "talukas": [
            {"name_gu": "મોડાસા", "name_en": "Modasa"},
            {"name_gu": "બાયડ", "name_en": "Bayad"},
            {"name_gu": "ભિલોડા", "name_en": "Bhiloda"},
            {"name_gu": "ધનસુરા", "name_en": "Dhansura"},
            {"name_gu": "માલપુર", "name_en": "Malpur"},
            {"name_gu": "મેઘરજ", "name_en": "Meghraj"}
        ]
    },
    {
        "name_gu": "ગીર સોમનાથ", "name_en": "Gir Somnath", "code": "GJ-32",
        "talukas": [
            {"name_gu": "વેરાવળ", "name_en": "Veraval"},
            {"name_gu": "તાલાલા", "name_en": "Talala"},
            {"name_gu": "કોડિનાર", "name_en": "Kodinar"},
            {"name_gu": "ઉના", "name_en": "Una"},
            {"name_gu": "સુત્રાપાડા", "name_en": "Sutrapada"},
            {"name_gu": "ગીર ગઢડા", "name_en": "Gir Gadhada"}
        ]
    },
    {
        "name_gu": "બોટાદ", "name_en": "Botad", "code": "GJ-33",
        "talukas": [
            {"name_gu": "બોટાદ", "name_en": "Botad"},
            {"name_gu": "ગઢડા", "name_en": "Gadhada"},
            {"name_gu": "બરવાળા", "name_en": "Barwala"},
            {"name_gu": "રાણપુર", "name_en": "Ranpur"}
        ]
    },
    {
        "name_gu": "છોટા ઉદેપુર", "name_en": "Chhota Udepur", "code": "GJ-34",
        "talukas": [
            {"name_gu": "છોટા ઉદેપુર", "name_en": "Chhota Udepur"},
            {"name_gu": "બોડેલી", "name_en": "Bodeli"},
            {"name_gu": "જેતપુર પાવી", "name_en": "Jetpur Pavi"},
            {"name_gu": "કવાંટ", "name_en": "Kavant"},
            {"name_gu": "નસવાડી", "name_en": "Nasvadi"},
            {"name_gu": "સંખેડા", "name_en": "Sankheda"}
        ]
    },
    {
        "name_gu": "મહીસાગર", "name_en": "Mahisagar", "code": "GJ-35",
        "talukas": [
            {"name_gu": "લુણાવાડા", "name_en": "Lunawada"},
            {"name_gu": "સંતરામપુર", "name_en": "Santrampur"},
            {"name_gu": "કડાણા", "name_en": "Kadana"},
            {"name_gu": "વીરપુર", "name_en": "Virpur"},
            {"name_gu": "બાલાસિનોર", "name_en": "Balasinor"},
            {"name_gu": "ખાનપુર", "name_en": "Khanpur"}
        ]
    },
    {
        "name_gu": "મોરબી", "name_en": "Morbi", "code": "GJ-36",
        "talukas": [
            {"name_gu": "મોરબી", "name_en": "Morbi"},
            {"name_gu": "વાંકાનેર", "name_en": "Wankaner"},
            {"name_gu": "હળવદ", "name_en": "Halvad"},
            {"name_gu": "ટંકારા", "name_en": "Tankara"},
            {"name_gu": "માળિયા મિયાણા", "name_en": "Maliya Miyana"}
        ]
    },
    {
        "name_gu": "દેવભૂમિ દ્વારકા", "name_en": "Devbhumi Dwarka", "code": "GJ-37",
        "talukas": [
            {"name_gu": "ખંભાળિયા", "name_en": "Khambhalia"},
            {"name_gu": "દ્વારકા", "name_en": "Dwarka"},
            {"name_gu": "કલ્યાણપુર", "name_en": "Kalyanpur"},
            {"name_gu": "ભાણવડ", "name_en": "Bhanvad"}
        ]
    }
]


def seed_all_33_districts_and_talukas():
    print("=" * 80)
    print("DRAFTSETU — GUJARAT 33 DISTRICTS & TALUKAS GEOGRAPHIC SEEDER")
    print("=" * 80)

    # Ensure tables exist
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    districts_added = 0
    districts_updated = 0
    talukas_added = 0
    talukas_updated = 0

    try:
        total_dist_in_plan = len(GUJARAT_33_DISTRICTS_DATA)
        print(f"Total Districts to process: {total_dist_in_plan}")
        assert total_dist_in_plan == 33, f"Expected exactly 33 districts, found {total_dist_in_plan}"

        for d_info in GUJARAT_33_DISTRICTS_DATA:
            # Check by code or name_gu or name_en
            dist = db.query(JantriDistrict).filter(
                (JantriDistrict.name_gu == d_info["name_gu"]) |
                (JantriDistrict.name_en == d_info["name_en"]) |
                (JantriDistrict.code == d_info["code"])
            ).first()

            if not dist:
                dist = JantriDistrict(
                    name_gu=d_info["name_gu"],
                    name_en=d_info["name_en"],
                    code=d_info["code"]
                )
                db.add(dist)
                db.flush()
                districts_added += 1
                print(f"✅ Added District #{dist.id}: {dist.name_gu} ({dist.name_en}) [{dist.code}]")
            else:
                # Update attributes if needed
                changed = False
                if not dist.name_en and d_info["name_en"]:
                    dist.name_en = d_info["name_en"]
                    changed = True
                if not dist.code and d_info["code"]:
                    dist.code = d_info["code"]
                    changed = True
                if changed:
                    districts_updated += 1
                    print(f"ℹ️ Updated District #{dist.id}: {dist.name_gu} ({dist.name_en}) [{dist.code}]")

            # Process Talukas under this district
            for t_info in d_info.get("talukas", []):
                tal = db.query(JantriTaluka).filter(
                    JantriTaluka.district_id == dist.id,
                    (
                        (JantriTaluka.name_gu == t_info["name_gu"]) |
                        (JantriTaluka.name_en == t_info["name_en"])
                    )
                ).first()

                if not tal:
                    tal = JantriTaluka(
                        district_id=dist.id,
                        name_gu=t_info["name_gu"],
                        name_en=t_info["name_en"]
                    )
                    db.add(tal)
                    talukas_added += 1
                else:
                    if not tal.name_en and t_info["name_en"]:
                        tal.name_en = t_info["name_en"]
                        talukas_updated += 1

        db.commit()

        # Final Verification
        final_dist_count = db.query(JantriDistrict).count()
        final_tal_count = db.query(JantriTaluka).count()

        print("\n" + "-" * 80)
        print("SEEDING SUMMARY:")
        print(f"  • Total Districts in Database: {final_dist_count} / 33")
        print(f"  • New Districts Added: {districts_added}")
        print(f"  • Districts Updated: {districts_updated}")
        print(f"  • Total Talukas in Database: {final_tal_count}")
        print(f"  • New Talukas Added: {talukas_added}")
        print(f"  • Talukas Updated: {talukas_updated}")
        print("-" * 80)

        assert final_dist_count >= 33, f"Expected at least 33 districts, found {final_dist_count}"
        print("✅ SUCCESS: All 33 Gujarat Districts & Talukas successfully seeded without duplicates!")

    except Exception as exc:
        db.rollback()
        print(f"❌ ERROR during seeding: {exc}")
        raise
    finally:
        db.close()

if __name__ == "__main__":
    seed_all_33_districts_and_talukas()
