import pytest

from say4win.langues import (
    LANGUES_PAR_DEFAUT,
    SEGMENT_SUIVANT_MIN,
    VOIX_PAR_DEFAUT,
    Detecteur,
    _rattacher,
    paragraphes,
    phrases,
    segmenter,
)


@pytest.fixture(scope="module")
def detecteur():
    return Detecteur(LANGUES_PAR_DEFAUT)


def textes(liste):
    return [phrase.texte for phrase in liste]


# Normalisation et découpage


def test_retours_a_la_ligne_simples_remplaces_par_des_espaces():
    copie_pdf = "Ceci est une phrase coupée\npar la mise en page\ndu PDF.\n\nNouveau  paragraphe."
    assert paragraphes(copie_pdf) == [
        "Ceci est une phrase coupée par la mise en page du PDF.",
        "Nouveau paragraphe.",
    ]


def test_lignes_vides_avec_espaces_et_fins_de_ligne_windows():
    assert paragraphes("Un.\r\n  \r\nDeux.") == ["Un.", "Deux."]


@pytest.mark.parametrize(
    ("texte", "attendu"),
    [
        ("Bonjour. Ça va ? Oui !", ["Bonjour.", "Ça va ?", "Oui !"]),
        ("Quoi ?! Vraiment... Bon.", ["Quoi ?!", "Vraiment...", "Bon."]),
        ("Il a dit « non. » Puis il est parti.", ["Il a dit « non. »", "Puis il est parti."]),
        ("Attendez… La suite.", ["Attendez…", "La suite."]),
        ("كيف حالك؟ أنا بخير.", ["كيف حالك؟", "أنا بخير."]),
        (
            "Pi vaut 3.14 environ. Voir www.exemple.fr pour plus.",
            ["Pi vaut 3.14 environ.", "Voir www.exemple.fr pour plus."],
        ),
        ("Sans ponctuation finale", ["Sans ponctuation finale"]),
    ],
)
def test_decoupage_en_phrases(texte, attendu):
    assert textes(phrases(texte)) == attendu


def test_les_paragraphes_coupent_les_phrases():
    liste = phrases("Titre sans point\n\nPremière phrase. Deuxième.")
    assert textes(liste) == ["Titre sans point", "Première phrase.", "Deuxième."]
    assert [p.debut_paragraphe for p in liste] == [True, True, False]


@pytest.mark.parametrize("texte", ["", "   \n\n ", "… --- !!!", "« »"])
def test_texte_vide_ou_sans_lettres(texte, detecteur):
    assert phrases(texte) == []
    assert segmenter(texte, detecteur) == []


def test_chiffres_seuls_conserves(detecteur):
    assert segmenter("2026", detecteur) == [("2026", "fr")]


# Détection


def test_langues_inconnues_refusees():
    with pytest.raises(ValueError):
        Detecteur(["fr", "xx"])
    with pytest.raises(ValueError):
        Detecteur([])


def test_une_seule_langue_active_lit_tout_dans_cette_langue():
    seul = Detecteur(["en"])
    assert segmenter("Bonjour à tous. Hello everyone, how are you?", seul) == [
        ("Bonjour à tous.", "en"),
        ("Hello everyone, how are you?", "en"),
    ]


@pytest.mark.parametrize(
    ("texte", "langue"),
    [
        ("La réunion de demain est reportée à la semaine prochaine.", "fr"),
        ("The meeting scheduled for tomorrow has been postponed.", "en"),
        ("تم تأجيل الاجتماع المقرر غدا إلى الأسبوع القادم.", "ar"),
    ],
)
def test_langue_d_une_phrase(detecteur, texte, langue):
    assert detecteur.estimer(texte)[0] == langue


def test_phrase_courte_non_jugee(detecteur):
    assert detecteur.estimer("OK.") is None


@pytest.mark.parametrize(
    ("estimations", "attendu"),
    [
        # Un changement demande 0,8 ; en dessous, la langue précédente est gardée.
        (
            [("fr", 0.9), ("en", 0.7), ("en", 0.85), None, ("fr", 0.6)],
            ["fr", "fr", "en", "en", "en"],
        ),
        # La première langue retenue ne demande que 0,5 ; les phrases d'avant la prennent.
        ([None, ("en", 0.3), ("en", 0.55), ("fr", 0.79)], ["en", "en", "en", "en"]),
        # Rien d'assez sûr : à décider sur le texte entier.
        ([None, ("fr", 0.3)], [None, None]),
    ],
)
def test_rattachement_avec_preference_pour_la_langue_precedente(estimations, attendu):
    assert _rattacher(estimations) == attendu


def test_detection_restreinte_aux_langues_actives():
    # Sans l'allemand parmi les langues actives, une phrase allemande est lue avec l'une
    # des langues actives, jamais en « de ».
    fr_en = Detecteur(["fr", "en"])
    code, _ = fr_en.langue("Das ist ein ganz normaler deutscher Satz über das Wetter.")
    assert code in {"fr", "en"}


# Segments


def test_texte_monolingue_premier_segment_d_une_phrase(detecteur):
    texte = (
        "La lecture commence vite. Le reste du paragraphe suit dans un seul segment. "
        "Cette troisième phrase aussi."
    )
    assert segmenter(texte, detecteur) == [
        ("La lecture commence vite.", "fr"),
        ("Le reste du paragraphe suit dans un seul segment. Cette troisième phrase aussi.", "fr"),
    ]


def test_texte_trilingue(detecteur):
    texte = (
        "Voici un paragraphe écrit en français pour commencer. Il contient deux phrases.\n\n"
        "This paragraph is written in English for the test. It also has two sentences.\n\n"
        "هذه الفقرة مكتوبة باللغة العربية من أجل الاختبار. وهي تحتوي على جملتين أيضا."
    )
    assert [code for _, code in segmenter(texte, detecteur)] == ["fr", "fr", "en", "ar"]


def test_changements_de_langue_au_fil_des_phrases(detecteur):
    texte = (
        "Je vais vous lire une citation célèbre. "
        "All the world is a stage, and all the men and women merely players. "
        "Elle est tirée de Comme il vous plaira, une pièce de Shakespeare."
    )
    assert segmenter(texte, detecteur) == [
        ("Je vais vous lire une citation célèbre.", "fr"),
        ("All the world is a stage, and all the men and women merely players.", "en"),
        ("Elle est tirée de Comme il vous plaira, une pièce de Shakespeare.", "fr"),
    ]


def test_mot_etranger_isole_sans_changement_de_voix(detecteur):
    texte = (
        "Nous avons parlé de ce projet hier soir. "
        "Il faudra organiser un brainstorming avec toute l'équipe la semaine prochaine. "
        "Je vous enverrai le compte rendu demain matin."
    )
    assert {code for _, code in segmenter(texte, detecteur)} == {"fr"}


@pytest.mark.parametrize(
    "phrase",
    ["Le meeting est à 10h.", "J'ai lu ton email ce matin."],
)
def test_anglicisme_sans_changement_de_voix(detecteur, phrase):
    texte = f"Voici le programme de la journée de demain. {phrase} Merci de prévenir l'équipe."
    assert {code for _, code in segmenter(texte, detecteur)} == {"fr"}


def test_mot_francais_dans_une_phrase_anglaise(detecteur):
    texte = "We spent a lovely evening in Paris last week. We had a rendez-vous at the café."
    assert {code for _, code in segmenter(texte, detecteur)} == {"en"}


def test_phrase_courte_prend_la_langue_precedente(detecteur):
    texte = "The weather is lovely today in London. Merci. It will rain tomorrow though."
    assert segmenter(texte, detecteur) == [
        ("The weather is lovely today in London.", "en"),
        ("Merci. It will rain tomorrow though.", "en"),
    ]


def test_phrase_courte_en_tete_prend_la_langue_suivante(detecteur):
    texte = "OK. Nous allons maintenant passer au point suivant de l'ordre du jour."
    assert [code for _, code in segmenter(texte, detecteur)] == ["fr", "fr"]


def test_texte_court_juge_dans_son_ensemble(detecteur):
    assert segmenter("Hello.", detecteur) == [("Hello.", "en")]
    assert segmenter("مرحبا.", detecteur) == [("مرحبا.", "ar")]


def test_texte_court_incertain_lu_dans_la_langue_de_repli():
    assert segmenter("123 456", Detecteur(["ar", "fr"])) == [("123 456", "ar")]


def test_paragraphes_joints_par_un_retour_a_la_ligne(detecteur):
    texte = "Premier paragraphe en français.\n\nDeuxième paragraphe.\n\nTroisième paragraphe."
    assert segmenter(texte, detecteur)[1] == ("Deuxième paragraphe.\nTroisième paragraphe.", "fr")


def test_segment_trop_long_coupe_a_une_frontiere_de_phrase(detecteur):
    phrase = "Cette phrase française sert à remplir un très long paragraphe. "
    texte = phrase * 80
    segments = segmenter(texte, detecteur, segment_max=500)
    assert all(len(s) <= 500 for s, _ in segments)
    assert all(s.endswith("paragraphe.") for s, _ in segments)
    assert " ".join(s for s, _ in segments) == texte.strip()


def test_phrase_unique_plus_longue_que_la_limite_conservee(detecteur):
    longue = "mot " * 200 + "fin."
    texte = "Première phrase normale. " + longue
    segments = segmenter(texte, detecteur, segment_max=100)
    assert segments[1][0] == longue


def test_toutes_les_langues_par_defaut_ont_une_voix():
    assert set(LANGUES_PAR_DEFAUT) == set(VOIX_PAR_DEFAUT)


# Règle de l'alphabet pour les phrases courtes (bogue trouvé à l'étape 5)


def test_phrase_arabe_courte_garde_sa_langue(detecteur):
    texte = "The weather is lovely today in London. شكرا. It will rain tomorrow though."
    assert segmenter(texte, detecteur) == [
        ("The weather is lovely today in London.", "en"),
        ("شكرا.", "ar"),
        ("It will rain tomorrow though.", "en"),
    ]


def test_mot_francais_court_dans_un_texte_anglais_reste_en_anglais(detecteur):
    texte = "We finally finished the whole project yesterday. Voilà. Now we can rest a bit."
    assert {code for _, code in segmenter(texte, detecteur)} == {"en"}


def test_alphabet_propre_a_une_seule_langue_active():
    detecteur = Detecteur(["fr", "ru", "zh", "ja"])
    assert detecteur.estimer("Привет.") == ("ru", 1.0)
    assert detecteur.estimer("ありがとう。") == ("ja", 1.0)
    # Les idéogrammes seuls servent au chinois et au japonais : pas de décision.
    assert detecteur.estimer("東京。") is None
    assert detecteur.estimer("Merci.") is None


def test_alphabet_d_une_langue_inactive_ignore(detecteur):
    assert detecteur.estimer("Привет.") is None


# Long silence après la première phrase (bug de l'étape 5 bis) : tout le reste formait un
# seul segment de plus de 1000 caractères, dont la synthèse (une vingtaine de secondes)
# durait bien plus que la lecture de la première phrase.


def test_segments_progressifs_apres_la_premiere_phrase(detecteur):
    phrase = "Le panneau de lecture est affiché pendant toute la durée de la synthèse."
    texte = " ".join([phrase] * 16)  # environ 1170 caractères
    tailles = [len(s) for s, _ in segmenter(texte, detecteur)]
    assert tailles[0] == len(phrase)
    assert tailles[1] <= SEGMENT_SUIVANT_MIN
    # Chaque segment au plus deux fois plus long que le précédent (ou le minimum).
    for precedent, courant in zip(tailles, tailles[1:], strict=False):
        assert courant <= max(SEGMENT_SUIVANT_MIN, 2 * precedent + 1)
    assert sum(tailles) + len(tailles) - 1 == len(texte)


def test_segments_progressifs_plafonnes(detecteur):
    phrase = "Cette phrase sert seulement à remplir un très long texte monolingue."
    texte = " ".join([phrase] * 80)
    segments = segmenter(texte, detecteur, segment_max=600)
    assert all(len(s) <= 600 for s, _ in segments)
    assert max(len(s) for s, _ in segments) > 500
