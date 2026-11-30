"""District reference data: English name -> Devanagari name, per state."""

_UP = """Agra=आगरा;Aligarh=अलीगढ़;Ambedkar Nagar=अंबेडकर नगर;Amethi=अमेठी;Amroha=अमरोहा;Auraiya=औरैया;
Ayodhya=अयोध्या;Azamgarh=आजमगढ़;Baghpat=बागपत;Bahraich=बहराइच;Ballia=बलिया;Balrampur=बलरामपुर;Banda=बांदा;
Barabanki=बाराबंकी;Bareilly=बरेली;Basti=बस्ती;Bhadohi=भदोही;Bijnor=बिजनौर;Budaun=बदायूं;Bulandshahr=बुलंदशहर;
Chandauli=चंदौली;Chitrakoot=चित्रकूट;Deoria=देवरिया;Etah=एटा;Etawah=इटावा;Farrukhabad=फर्रुखाबाद;Fatehpur=फतेहपुर;
Firozabad=फिरोजाबाद;Gautam Buddha Nagar=गौतम बुद्ध नगर;Ghaziabad=गाजियाबाद;Ghazipur=गाजीपुर;Gonda=गोंडा;
Gorakhpur=गोरखपुर;Hamirpur=हमीरपुर;Hapur=हापुड़;Hardoi=हरदोई;Hathras=हाथरस;Jalaun=जालौन;Jaunpur=जौनपुर;Jhansi=झांसी;
Kannauj=कन्नौज;Kanpur Dehat=कानपुर देहात;Kanpur Nagar=कानपुर नगर;Kasganj=कासगंज;Kaushambi=कौशांबी;
Kushinagar=कुशीनगर;Lakhimpur Kheri=लखीमपुर खीरी;Lalitpur=ललितपुर;Lucknow=लखनऊ;Maharajganj=महाराजगंज;Mahoba=महोबा;
Mainpuri=मैनपुरी;Mathura=मथुरा;Mau=मऊ;Meerut=मेरठ;Mirzapur=मिर्जापुर;Moradabad=मुरादाबाद;
Muzaffarnagar=मुजफ्फरनगर;Pilibhit=पीलीभीत;Pratapgarh=प्रतापगढ़;Prayagraj=प्रयागराज;Raebareli=रायबरेली;Rampur=रामपुर;
Saharanpur=सहारनपुर;Sambhal=संभल;Sant Kabir Nagar=संत कबीर नगर;Shahjahanpur=शाहजहांपुर;Shamli=शामली;
Shravasti=श्रावस्ती;Siddharthnagar=सिद्धार्थनगर;Sitapur=सीतापुर;Sonbhadra=सोनभद्र;Sultanpur=सुल्तानपुर;Unnao=उन्नाव;
Varanasi=वाराणसी"""

STATES: dict[str, dict[str, str]] = {
    "Uttar Pradesh": dict(pair.strip().split("=") for pair in _UP.split(";")),
}
ALIASES = {
    "banaras": "Varanasi", "बनारस": "Varanasi", "kashi": "Varanasi", "allahabad": "Prayagraj", "इलाहाबाद": "Prayagraj",
    "faizabad": "Ayodhya", "kanpur": "Kanpur Nagar", "कानपुर": "Kanpur Nagar", "noida": "Gautam Buddha Nagar",
    "नोएडा": "Gautam Buddha Nagar", "rae bareli": "Raebareli", "रायबरेली": "Raebareli",
}
COMMON = ["Lucknow", "Varanasi", "Prayagraj", "Sitapur", "Gorakhpur", "Kanpur Nagar", "Barabanki", "Agra"]


def in_state(district: str, state: str) -> bool:
    return district in STATES.get(state, {})


def names() -> dict[str, str]:
    return {en: hi for districts in STATES.values() for en, hi in districts.items()}
