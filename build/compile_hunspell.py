import os
import json
import re
import sys

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

# utf8_flag_mapping and generate_grammar_rules are siblings in build/. Python only
# adds this directory to sys.path when the file is run as a script, so importing
# compile_dictionary from elsewhere (e.g. tools/) would otherwise fail.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from utf8_flag_mapping import LONG_TO_UTF8, remap_flag_string
from build_common import (
    COMPOUND_SET as _COMPOUND_SET,
    SUPERSCRIPT_DIGITS,
    VIRTUAL_STEMS as _VIRTUAL_STEMS,
    tr_lower,
    tr_title,
    tr_upper,
)


# Vowels definition
TURKISH_VOWELS = 'aeıioöuüâîûAEIİOÖUÜÂÎÛ'
TURKISH_VOWELS_LOWER = 'aeıioöuüâîû'
FRONT_VOWELS = set('eiöüîEİÖÜÎ')
BACK_VOWELS  = set('aıouâûAIOUÂÛ')

def _tlc(s: str) -> str:
    return tr_lower(s)

def get_last_vowel(word):
    for ch in reversed(word):
        if ch in TURKISH_VOWELS:
            return _tlc(ch)
    return None

def turkish_capitalize(s: str) -> str:
    return tr_title(s)

ALL_CAPS_ABBREVS = {'abd', 'dna', 'gps', 'uuı', 'uv', 'bbc', 'vr', 'eeg', 'yz', 'sscb', 'esa', 'rfid', 'dehb', 'mit', 'ngc', 'hiv', 'sls', 'atp', 'cern', 'iq', 'tl'}

CASE_PRESERVED_OVERRIDES = {
    'khz': 'KHz',
    'mhz': 'MHz',
    'eugh': 'EuGH',
    'amerika birleşik devletleri': 'Amerika Birleşik Devletleri',
    'wi-fi': 'Wi-Fi',
    'spacex': 'SpaceX',
    'chatgpt': 'ChatGPT',
    'openai': 'OpenAI',
    'playstation': 'PlayStation',
    'deepmind': 'DeepMind',
    'midjourney': 'Midjourney',
    'github': 'GitHub',
    'gitlab': 'GitLab',
    'tiktok': 'TikTok',
    'youtube': 'YouTube',
    'seaorbiter': 'SeaOrbiter',
    'bytedance': 'ByteDance',
    'palantir': 'Palantir',
    'whatsapp': 'WhatsApp',
    'linkedin': 'LinkedIn',
}

DUAL_VOICING_NOUNS = {'teleskop', 'radyoteleskop', 'stereoskop', 'bergamot', 'baç'}

def turkish_upper(s: str) -> str:
    return tr_upper(s)

def get_voiced_stem(lemma: str) -> str:
    if not lemma:
        return ""
    last_char = _tlc(lemma[-1])
    if last_char == 'k':
        if _tlc(lemma).endswith('nk'):
            return lemma[:-1] + 'g'
        if len(lemma) >= 2 and _tlc(lemma[-2]) in 'çfhkpsştbcdgğjlmnrvyz':
            return lemma  # e.g. kesk, kask, park do not voice to ğ
        return lemma[:-1] + 'ğ'
    if last_char == 'g':
        if len(lemma) >= 2 and _tlc(lemma[-2]) not in TURKISH_VOWELS_LOWER:
            return lemma  # e.g. miting, holding, puding, reyting, şezlong, bumerang never voice to ğ
        return lemma[:-1] + 'ğ'
    voicing_map = {'p': 'b', 'ç': 'c', 't': 'd'}
    if last_char in voicing_map:
        return lemma[:-1] + voicing_map[last_char]
    return lemma

def capitalize_word(s: str, base_lkey: str) -> str:
    if base_lkey in CASE_PRESERVED_OVERRIDES:
        return CASE_PRESERVED_OVERRIDES[base_lkey]
    if base_lkey in ALL_CAPS_ABBREVS:
        return turkish_upper(s)
    return turkish_capitalize(s)

def get_poss3sg_stems(lemma: str, voicing: bool = False) -> list[str]:
    if not lemma:
        return []
    
    # Detect last vowel
    lv = None
    for ch in reversed(lemma):
        if _tlc(ch) in TURKISH_VOWELS_LOWER:
            lv = _tlc(ch)
            break
    if not lv:
        lv = 'a'
        
    # Suffix vowel selection
    if lv in 'aıâ':
        s_vow = 'ı'
    elif lv in 'eiî':
        s_vow = 'i'
    elif lv in 'ouû':
        s_vow = 'u'
    else:
        s_vow = 'ü'
        
    # Check if ends in vowel
    ends_vow = _tlc(lemma[-1]) in TURKISH_VOWELS_LOWER
    
    if ends_vow:
        return [lemma + 's' + s_vow]
    else:
        # Consonant ending - check for voicing
        base = lemma[:-1]
        last_char = _tlc(lemma[-1])
        
        # Voicing rules
        voiced_char = last_char
        if last_char == 'k':
            if _tlc(lemma).endswith('nk'):
                voiced_char = 'g'
            else:
                voiced_char = 'ğ'
        elif last_char == 'p':
            voiced_char = 'b'
        elif last_char == 't':
            voiced_char = 'd'
        elif last_char == 'g':
            voiced_char = 'ğ' if (len(lemma) < 2 or _tlc(lemma[-2]) in TURKISH_VOWELS_LOWER) else 'g'
        elif last_char == 'ç':
            voiced_char = 'c'
            
        if voiced_char != last_char and voicing:
            return [base + voiced_char + s_vow]
        else:
            return [lemma + s_vow]

def is_back_vowel(word):
    lv = get_last_vowel(word)
    if lv is None:
        return True # Default fallback
    return lv in 'aıouâû'

def ends_with_vowel(word):
    return len(word) > 0 and word[-1] in TURKISH_VOWELS

def compile_dictionary():
    import os
    base_dir = os.path.dirname(os.path.dirname(__file__))

    def lexicon_file(name: str, required: bool = True) -> str:
        """Resolve a lexicon input to an absolute path.

        Looks in lexicons/ first, then falls back to the CWD so the script
        still works when invoked from a directory holding loose inputs.
        Required inputs that are missing raise instead of being skipped —
        a build that silently drops a lexicon is never a valid build.
        """
        path = os.path.join(base_dir, 'lexicons', name)
        if os.path.exists(path):
            return path
        if os.path.exists(name):
            return name
        if required:
            raise FileNotFoundError(
                f"Required lexicon '{name}' not found in "
                f"{os.path.join(base_dir, 'lexicons')} or {os.getcwd()}"
            )
        return ""

    lexicon_path = lexicon_file('zemberek_lexicon.json')
    print(f"Reading {lexicon_path}...")
    with open(lexicon_path, 'r', encoding='utf-8') as f:
        lexicon = json.load(f)
        
    print(f"Loaded {len(lexicon)} entries from lexicon.")

    # -----------------------------------------------------------------------
    # TDK + Dil Derneği: authoritative sources of truth
    # -----------------------------------------------------------------------
    # Every word in either list must appear in tr.dic.
    # Zemberek is used only as a morphological helper — any Zemberek entry
    # whose lemma is not in TDK or Dil Derneği is excluded.
    def _tlc(s):
        """Turkish lowercase (I→ı, İ→i)."""
        return s.replace('I', 'ı').replace('İ', 'i').lower()

    _raw_dir = os.path.join(base_dir, 'raw_data')
    _tdk_set = set()
    _dd_set = set()
    
    for _fname, _target_set in [('tdk_words.txt', _tdk_set), ('dil_dernegi_words.txt', _dd_set)]:
        _fpath = os.path.join(_raw_dir, _fname)
        if not os.path.exists(_fpath):
            raise FileNotFoundError(
                f"Required authority wordlist '{_fname}' not found in {_raw_dir}. "
                f"Without it the Zemberek filter below would discard the entire lexicon."
            )
        with open(_fpath, encoding='utf-8') as _f:
            for _line in _f:
                _w = _line.strip()
                if not _w:
                    continue
                if '/' in _w:
                    _head, _, _alt = _w.partition('/')
                    _target_set.add(_tlc(_head))
                    _prefix = _head.rsplit(' ', 1)[0] if ' ' in _head else ''
                    _target_set.add(_tlc(f"{_prefix} {_alt}".strip()))
                    continue
                _target_set.add(_tlc(_w))
                
    def _strip_hat(s):
        return s.replace('â','a').replace('î','i').replace('û','u')

    _authority_set = set(_dd_set)
    _dd_unhatted_map = {}
    for w in _dd_set:
        unhatted = _strip_hat(w)
        if unhatted not in _dd_unhatted_map:
            _dd_unhatted_map[unhatted] = set()
        _dd_unhatted_map[unhatted].add(w)

    # Distinct unhatted words in TDK that have a different meaning from Dil Derneği's hatted version
    UNHATTED_EXCEPTIONS = {'ademiyet'}

    HATTED_PREFERRED_MAP = {
        'dahili': 'dâhilî', 'milli': 'millî', 'resmi': 'resmî', 'dini': 'dinî',
        'derhal': 'derhâl', 'halbuki': 'hâlbuki', 'halsiz': 'hâlsiz', 'haliyle': 'hâliyle',
        'ebedi': 'ebedî', 'ezeli': 'ezelî', 'fenni': 'fennî', 'ilmi': 'ilmî',
        'irsi': 'irsî', 'nakdi': 'nakdî', 'zati': 'zatî', 'zihni': 'zihnî',
        'zifiri': 'zifirî', 'şekli': 'şeklî', 'şemsi': 'şemsî', 'şimali': 'şimalî',
        'zahiri': 'zahirî', 'beşeri': 'beşerî', 'cebri': 'cebrî', 'cehennemi': 'cehennemî',
        'cezri': 'cezrî', 'edebi': 'edebî', 'ehli': 'ehlî', 'elifi': 'elifî',
        'esatiri': 'esatirî', 'feri': 'ferî', 'fiili': 'fiilî', 'harbi': 'harbî',
        'harici': 'haricî', 'hayali': 'hayalî', 'keyfi': 'keyfî', 'laciverdi': 'laciverdî',
        'ladini': 'ladinî', 'mahşeri': 'mahşerî', 'nakli': 'naklî', 'sermesti': 'sermestî',
        'tahini': 'tahinî', 'tahriri': 'tahrirî', 'takribi': 'takribî', 'tatbiki': 'tatbikî',
        'tedrici': 'tedricî', 'temsili': 'temsilî', 'tenkidi': 'tenkidî', 'terkibi': 'terkibî',
        'zevali': 'zevalî', 'ilahi': 'ilahî', 'bekarlık': 'bekârlık', 'mahkumluk': 'mahkûmluk',
        'karlı': 'kârlı', 'karlılık': 'kârlılık', 'karlıca': 'kârlıca', 'isyankarlık': 'isyankârlık',
        'fedakarlık': 'fedakârlık', 'sahtekarlık': 'sahtekârlık', 'tehditkar': 'tehditkâr',
        'şivekar': 'şivekâr', 'sanatkar': 'sanatkâr', 'yaran': 'yâran', 'yarence': 'yârence',
        'yarenlik': 'yârenlik', 'sükunetle': 'sükûnetle', 'sükut': 'sükût', 'nükul': 'nükûl',
        'melekut': 'melekût', 'aliyyülala': 'aliyyülâlâ', 'arşıala': 'arşıâlâ',
        'behemehal': 'behemehâl', 'alemşümullük': 'âlemşümullük', 'acizlik': 'âcizlik',
        'aşıklı': 'âşıklı', 'aşıklık': 'âşıklık', 'varislik': 'vârislik', 'varissiz': 'vârissiz',
        'dahilik': 'dâhilik', 'daimilik': 'daimîlik', 'kamillik': 'kâmillik',
        'zekasızlık': 'zekâsızlık', 'ilmihal': 'ilmihâl', 'tercümeihal': 'tercümeihâl',
        'hüsnühal': 'hüsnühâl', 'hallenmek': 'hâllenmek', 'hallice': 'hâllice',
        'halsizlik': 'hâlsizlik', 'halsizce': 'hâlsizce', 'hayasız': 'hayâsız',
        'hemhal': 'hemhâl', 'hemhallik': 'hemhâllik', 'batıni': 'bâtıni',
        'celalilik': 'celâlilik', 'ceylanpınar': 'ceylânpınar', 'misakımilli': 'misakımillî',
        'muhammedi': 'muhammedî', 'mağribi': 'mağribî', 'habeşi': 'habeşî',
        'avdeti': 'avdetî', 'lamekan': 'lamekân', 'şehriyar': 'şehriyâr',
        'zülfüyar': 'zülfüyâr', 'narıbeyza': 'nârıbeyza', 'gülgun': 'gülgûn',
        'kündekari': 'kündekâri', 'merkezilik': 'merkezîlik', 'metinlik': 'metînlik'
    }

    for w in _tdk_set | _dd_set:
        w_lower = _tlc(w)
        if w_lower in ('choice',):
            continue
        _authority_set.add(w)
    for hatted in HATTED_PREFERRED_MAP.values():
        _authority_set.add(hatted)
        
    print(f"Authority set: {len(_authority_set):,} words from TDK + Dil Derneği.")

    # Filter Zemberek: keep only entries whose lemma is in TDK or Dil Derneği
    _before_filter = len(lexicon)
    lexicon = [e for e in lexicon if _tlc(e.get('lemma', '')) in _authority_set and _tlc(e.get('lemma', '')) != 'choice']
    print(f"Zemberek filtered: {_before_filter} -> {len(lexicon)} "
          f"({_before_filter - len(lexicon)} Zemberek-only entries removed.)")
    # Load custom entries and filter strictly against TDK/DD authority set & proper nouns
    raw_custom_entries = []
    custom_entries_path = lexicon_file('custom_entries.json', required=False)
    if custom_entries_path and os.path.exists(custom_entries_path):
        with open(custom_entries_path, 'r', encoding='utf-8') as f:
            raw_custom_entries = json.load(f)
    else:
        alt_path = os.path.join(base_dir, 'raw_data', 'custom_entries.json')
        if not os.path.exists(alt_path):
            raise FileNotFoundError(
                f"Required custom entries file 'custom_entries.json' not found in "
                f"{os.path.join(base_dir, 'lexicons')} or {os.path.join(base_dir, 'raw_data')}."
            )
        with open(alt_path, 'r', encoding='utf-8') as f:
            raw_custom_entries = json.load(f)


    ENGLISH_WORDS = {
        'choice', 'children', 'chocolate', 'computer', 'freedom', 'table', 'pupil',
        'husband', 'bread', 'chair', 'clothes', 'drink', 'float', 'flour', 'grow', 'height',
        'hobby', 'hundred', 'hungry', 'knife', 'learn', 'lower', 'newspaper', 'plane', 'polite',
        'position', 'provide', 'question', 'scissors', 'shade', 'skill', 'sometimes', 'speak',
        'telephone', 'tennis', 'tooth', 'twice', 'worry', 'yours', 'actor', 'already', 'amount',
        'answer', 'anytime', 'besides', 'compare', 'contain', 'depend', 'dress', 'either',
        'everyone', 'examination', 'except', 'excited', 'expect', 'expensive', 'explain', 'fix',
        'forget', 'grandfather', 'hurry', 'important', 'introduce', 'invent', 'low', 'opposite',
        'own', 'period', 'prevent', 'remind', 'successful', 'therefore', 'thick', 'wait', 'worst',
        'warm', 'why', 'without', 'appear', 'bring', 'careful', 'cloudy', 'complete', 'grass',
        'island', 'matter', 'needle', 'neighbour', 'night', 'often', 'press', 'ready', 'remember',
        'square', 'store', 'sword', 'teach', 'these', 'tonight', 'vegetable', 'after', 'again',
        'almost', 'along', 'always', 'another', 'around', 'before', 'behind', 'between', 'both',
        'build', 'business', 'call', 'capital', 'catch', 'center', 'century', 'chance', 'change',
        'clean', 'clear', 'close', 'color', 'common', 'company', 'could', 'country', 'course',
        'cover', 'cross', 'daily', 'dark', 'decide', 'deep', 'develop', 'different', 'difficult',
        'direct', 'discover', 'distance', 'dollar', 'door', 'during', 'early', 'earth', 'easy',
        'edge', 'effect', 'effort', 'eight', 'energy', 'enough', 'enter', 'entire', 'equal',
        'especially', 'even', 'event', 'every', 'exact', 'example', 'experience', 'face', 'fact',
        'fall', 'family', 'fast', 'father', 'feel', 'field', 'fight', 'figure', 'fill', 'final',
        'find', 'fine', 'finger', 'finish', 'fire', 'first', 'fish', 'five', 'floor', 'flow',
        'flower', 'follow', 'food', 'foot', 'force', 'foreign', 'forest', 'form', 'forward',
        'found', 'four', 'friend', 'front', 'full', 'future', 'game', 'garden', 'general',
        'girl', 'give', 'glass', 'gold', 'good', 'government', 'great', 'green', 'ground',
        'group', 'half', 'hand', 'happen', 'happy', 'hard', 'have', 'head', 'hear', 'heart',
        'heavy', 'help', 'here', 'high', 'history', 'hold', 'home', 'hope', 'horse', 'hospital',
        'hot', 'hour', 'house', 'human', 'idea', 'image', 'include', 'industry', 'information',
        'inside', 'instead', 'interest', 'into', 'island', 'issue', 'item', 'join', 'just',
        'keep', 'kill', 'kind', 'king', 'know', 'knowledge', 'land', 'language', 'large',
        'last', 'late', 'laugh', 'lead', 'leader', 'leave', 'left', 'less', 'letter', 'level',
        'life', 'light', 'like', 'line', 'list', 'listen', 'little', 'live', 'local', 'long',
        'look', 'lose', 'love', 'main', 'major', 'make', 'many', 'market', 'marry', 'match',
        'material', 'mean', 'measure', 'meet', 'member', 'memory', 'middle', 'might', 'mile',
        'mind', 'minute', 'miss', 'modern', 'moment', 'money', 'month', 'moon', 'more',
        'morning', 'most', 'mother', 'mountain', 'mouth', 'move', 'much', 'music', 'must',
        'name', 'nation', 'nature', 'near', 'necessary', 'neck', 'need', 'never', 'next',
        'night', 'nine', 'none', 'north', 'note', 'nothing', 'notice', 'number', 'occur',
        'offer', 'office', 'officer', 'often', 'once', 'only', 'open', 'operation', 'order',
        'other', 'outside', 'page', 'pain', 'paint', 'pair', 'paper', 'parent', 'part',
        'particular', 'party', 'pass', 'past', 'patient', 'pattern', 'peace', 'people', 'per',
        'perform', 'period', 'person', 'picture', 'piece', 'place', 'plan', 'plant', 'play',
        'point', 'police', 'policy', 'poor', 'popular', 'population', 'position', 'possible',
        'power', 'practice', 'prepare', 'present', 'president', 'press', 'pretty', 'price',
        'private', 'probably', 'problem', 'process', 'produce', 'product', 'program', 'project',
        'property', 'protect', 'prove', 'provide', 'public', 'pull', 'purpose', 'push', 'put',
        'quality', 'question', 'quick', 'quite', 'race', 'radio', 'raise', 'range', 'rate',
        'rather', 'reach', 'read', 'ready', 'real', 'reality', 'realize', 'really', 'reason',
        'receive', 'recent', 'record', 'reduce', 'reflect', 'region', 'relate', 'relationship',
        'religious', 'remain', 'remember', 'remove', 'report', 'represent', 'require', 'research',
        'resource', 'respond', 'response', 'rest', 'result', 'return', 'reveal', 'rich',
        'ride', 'right', 'rise', 'risk', 'road', 'role', 'room', 'rule', 'run',
        'safe', 'same', 'save', 'scene', 'school', 'science', 'scientist', 'score', 'sea',
        'season', 'seat', 'second', 'section', 'security', 'see', 'seek', 'seem', 'sell',
        'send', 'senior', 'sense', 'series', 'serious', 'serve', 'service', 'set', 'seven',
        'several', 'sex', 'sexual', 'shake', 'share', 'she', 'shoot', 'short', 'shot',
        'should', 'shoulder', 'side', 'sign', 'significant', 'similar', 'simple',
        'simply', 'since', 'sing', 'single', 'sister', 'sit', 'site', 'situation', 'six',
        'size', 'skill', 'skin', 'small', 'smile', 'social', 'society', 'soldier', 'some',
        'somebody', 'someone', 'something', 'sometimes', 'son', 'song', 'soon', 'sort',
        'sound', 'source', 'south', 'southern', 'space', 'speak', 'special', 'specific',
        'speech', 'spend', 'sport', 'spring', 'staff', 'stage', 'stand', 'standard', 'star',
        'start', 'state', 'statement', 'station', 'stay', 'step', 'still', 'stock', 'stop',
        'store', 'story', 'strategy', 'street', 'strong', 'structure', 'student', 'study',
        'stuff', 'style', 'subject', 'success', 'successful', 'such', 'suddenly', 'suffer',
        'suggest', 'summer', 'support', 'sure', 'surface', 'system', 'table', 'take', 'talk',
        'task', 'tax', 'teach', 'teacher', 'team', 'technology', 'television',
        'ten', 'tend', 'term', 'test', 'than', 'thank', 'that', 'the', 'their', 'them',
        'themselves', 'then', 'theory', 'there', 'these', 'they', 'thing', 'think', 'third',
        'this', 'those', 'though', 'thought', 'thousand', 'threat', 'three', 'through',
        'throughout', 'throw', 'thus', 'time', 'today', 'together', 'tonight', 'too', 'top',
        'tough', 'toward', 'town', 'trade', 'traditional', 'training', 'travel',
        'treat', 'treatment', 'tree', 'trial', 'trip', 'trouble', 'true', 'truth', 'try',
        'turn', 'two', 'type', 'under', 'understand', 'unit', 'until', 'upon', 'use', 'usually',
        'value', 'various', 'very', 'victim', 'view', 'violence', 'visit', 'voice', 'vote',
        'wait', 'walk', 'wall', 'want', 'war', 'watch', 'water', 'way', 'weapon', 'wear',
        'week', 'weight', 'well', 'west', 'western', 'what', 'whatever', 'when', 'where',
        'whether', 'which', 'while', 'white', 'who', 'whole', 'whom', 'whose', 'why', 'wide',
        'wife', 'will', 'win', 'wind', 'window', 'wish', 'with', 'within', 'without', 'woman',
        'wonder', 'word', 'work', 'worker', 'world', 'worry', 'would', 'write', 'writer',
        'wrong', 'yard', 'yeah', 'year', 'yes', 'yet', 'you', 'young', 'your', 'yourself'
    }

    FALSE_NEGATIVE_STEMS = {
        'ü', 'bi', 'enç', 'havşa', 'ikil', 'gelimli', 'cümlesi',
        'urmak', 'pur', 'aysal', 'sahin', 'dölenme', 'çet', 'dölenmek',
        'lavan', 'semek', 'donurmak', 'donurma', 'kesği', 'kesğin', 'küfretmen', 'ayaklamak',
        'humum', 'çakırmak', 'deb', 'kesğ', 'donur', 'mesin', 'mes', 'kany',
        'choice', 'wide', 'biin', 'gog',
        'mebsim', 'ornegin', 'osmanlica', 'sehir', 'yada', 'memik', 'dokum', 'effe',
        'öl', 'mezhebi',
        'icada', 'ica', 'icad', 'wid', 'choi', 'turunun', 'yasanan', 'zarfi', 'boynız', 'yasamazken', 'çalışılabileceğ',
        'yili', 'yilin', 'yil', 'yillik', 'yildir', 'hiz', 'hizli', 'hurriyet', 'ozel', 'lutfen', 'gun', 'bır',
        'dis', 'tsl', 'eim', 'aız', 'ihı', 'diger', 'icinde', 'icine', 'icin', 'guvenligi', 'insanlarin',
        'ozaman', 'ıcın', 'pluton', 'gura', 'uaz', 'ee', 'disi', 'gunu', 'ozellikle'
    }

    # Filter custom entries: Keep only entries that are in TDK / Dil Derneği authority set
    custom_entries = []
    for e in raw_custom_entries:
        lemma = e.get('lemma', '')
        lemma_lc = _tlc(lemma)
        if lemma_lc in ENGLISH_WORDS or lemma_lc in FALSE_NEGATIVE_STEMS:
            continue
        if lemma_lc in _authority_set:
            custom_entries.append(e)

    print(f"Loaded custom entries: {len(raw_custom_entries)} -> {len(custom_entries)}")

    # Load custom abbreviations (required)
    abbrev_path = lexicon_file('custom_abbreviations.json')
    with open(abbrev_path, 'r', encoding='utf-8') as f:
        abbrev_list = json.load(f)
    for a in abbrev_list:
        lemma = a.get('lemma', '')
        lemma_lc = _tlc(lemma)
        if lemma_lc in ENGLISH_WORDS or lemma_lc in FALSE_NEGATIVE_STEMS:
            continue
        if (lemma_lc in _dd_unhatted_map and lemma_lc not in _authority_set):
            continue
        custom_entries.append(a)
    print(f"Loaded {len(abbrev_list)} custom abbreviations.")

    # Load custom names (required)
    names_path = lexicon_file('custom_names.json')
    with open(names_path, 'r', encoding='utf-8') as f:
        names_list = json.load(f)
    for n in names_list:
        lemma = n.get('lemma', '')
        lemma_lc = _tlc(lemma)
        unhatted = _strip_hat(lemma_lc)
        if lemma_lc in ENGLISH_WORDS or lemma_lc in FALSE_NEGATIVE_STEMS:
            continue
        if (lemma_lc in _dd_unhatted_map and lemma_lc not in _authority_set) or (unhatted in _dd_unhatted_map and lemma_lc not in _authority_set):
            continue
        custom_entries.append(n)
    print(f"Loaded {len(names_list)} custom names.")

    # Load curated modern Turkish lexicon (Step 5) so verbs get full VB.. paradigms
    # and voicing/inverse-harmony stems get proper virtual stems cleanly.
    modern_path = lexicon_file('modern_turkish_lexicon.json', required=False)
    if modern_path and os.path.exists(modern_path):
        with open(modern_path, 'r', encoding='utf-8') as f:
            modern_list = json.load(f)
        _existing_lc = {_tlc(e.get('lemma', '')) for e in lexicon} | {_tlc(e.get('lemma', '')) for e in custom_entries}
        _modern_added = 0
        for m in modern_list:
            lemma = m.get('lemma', '')
            lemma_lc = _tlc(lemma)
            if not lemma_lc or lemma_lc in ENGLISH_WORDS or lemma_lc in FALSE_NEGATIVE_STEMS or lemma_lc in _existing_lc:
                continue
            custom_entries.append({
                'lemma': lemma,
                'pos': m.get('pos', 'Noun'),
                'attributes': list(m.get('attributes', [])),
            })
            _existing_lc.add(lemma_lc)
            _modern_added += 1
        print(f"Loaded {_modern_added} curated modern Turkish entries.")

    lexicon.extend(custom_entries)

    # Add every TDK|DD word not already covered by Zemberek or custom_entries.
    # For words that differ from a Zemberek entry only in circumflex spelling
    # (e.g. TDK "halen" vs Zemberek "hâlen"), transfer the Zemberek POS and
    # attributes so that morphological correctness (voicing, inverse harmony…)
    # is preserved despite the spelling reform.
    def _strip_hat(s):
        return s.replace('â','a').replace('î','i').replace('û','u')

    # Build a lookup: stripped-lowercase lemma -> full Zemberek entry
    # (used only for the circumflex-transfer logic below)
    _zem_by_stripped = {}
    with open(lexicon_path, encoding='utf-8') as _zf:
        _zem_all = json.load(_zf)
    for _ze in _zem_all:
        _key = _strip_hat(_tlc(_ze['lemma']))
        if _key not in _zem_by_stripped:
            _zem_by_stripped[_key] = _ze

    _covered = {_tlc(e.get('lemma', '')) for e in lexicon}
    _noun_ends_excl = {
        'parmak', 'ırmak', 'ekmek', 'yemek', 'çakmak', 'tokmak', 'yaşmak',
        'kaymak', 'ilmek', 'basamak', 'mercimek', 'damak', 'yumak', 'oymak',
        'yamak', 'hamak', 'sumak', 'kaçamak', 'kuymak', 'ramak', 'somak', 'tomak', 'emek'
    }
    _tdk_added = 0
    _attrs_transferred = 0
    # Dil Derneği wrongly lists front-variant derivatives of the back-harmony
    # loanword emlak ("emlakçi", "emlakçilik"); TDK has only the back forms
    # (emlakçı, emlakçılık). Exclude them so they are never accepted.
    _BAD_DD_VARIANTS = {'emlakçi', 'emlakçilik'}

    # -----------------------------------------------------------------------
    # TDK 2026 Dizin Official Morphological Attributes Extraction
    # -----------------------------------------------------------------------
    _tdk_dizin_path = os.path.join(_raw_dir, 'tdk_dizin_2026.json')
    _tdk_morph_map = {}
    _tdk_verb_voicing = set()
    if not os.path.exists(_tdk_dizin_path):
        raise FileNotFoundError(
            f"Required TDK 2026 morphological index not found: {_tdk_dizin_path}. "
            f"Cannot perform reproducible base compilation without it."
        )
    print(f"Reading TDK 2026 official morphological attributes from {_tdk_dizin_path}...")
    with open(_tdk_dizin_path, 'r', encoding='utf-8') as _tdf:
        _dizin_data = json.load(_tdf)
    for _entry in _dizin_data:
        _m = _entry.get('m', '').strip()
        _e = _entry.get('e', '').strip()
        if not _m or not _e or ' ' in _m:
            continue
        _e_clean = _e.lstrip('-')
        _mattrs = set()
        
        # Doubling: e.g. -ddi, -ffı, -bbi, -lli, -ssi, -mmi
        if len(_e_clean) >= 3 and _e_clean[0] == _e_clean[1] and _e_clean[0] in 'bcdfghjklmnprstvyz':
            _mattrs.add('Doubling')
            
        # LastVowelDrop: inner vowel drops (e.g. -kli, -hri, -kri, -czi)
        if len(_e_clean) >= 3 and _e_clean[0] in 'bcdfghjklmnprsştvyz' and _e_clean[1] in 'bcdfghjklmnprsştvyz' and len(_m) >= 3:
            _mattrs.add('LastVowelDrop')
            
        # Voicing:
        # For verbs, voicing only indicates stem mutation if the aorist is -der/-dar
        if _e_clean.startswith(('der', 'dar', 'diler', 'derler')):
            _mattrs.add('Voicing')
            _tdk_verb_voicing.add(_tlc(_m))
        elif not _m.endswith(('mak', 'mek')) and _m[-1] in 'pçtk' and _e_clean[0] in ('b', 'c', 'd', 'ğ'):
            _mattrs.add('Voicing')
            
        # Aorist:
        if _e_clean.startswith(('ar', 'er')):
            _mattrs.add('Aorist_A')
        elif _e_clean.startswith(('ır', 'ir', 'ur', 'ür')):
            _mattrs.add('Aorist_I')
            
        # InverseHarmony: thin suffixes on back-vowel stems ending in l, t, f
        _back_vowels = 'aıouâû'
        _last_v = None
        for _ch in reversed(_m):
            if _tlc(_ch) in 'aeıioöuüâîû':
                _last_v = _tlc(_ch)
                break
        if _last_v and _last_v in _back_vowels and _m[-1] in 'ltf' and 'Doubling' not in _mattrs:
            if any(_fv in _e_clean for _fv in ('e', 'i', 'ö', 'ü')):
                _mattrs.add('InverseHarmony')
                
        if _mattrs:
            _m_key = _tlc(_m)
            if _m_key not in _tdk_morph_map:
                _tdk_morph_map[_m_key] = set()
            _tdk_morph_map[_m_key].update(_mattrs)
    print(f"Loaded {len(_tdk_morph_map):,} stem morphological attributes directly from TDK 2026 dizin.")

    _completed_pos_path = lexicon_file('authority_pos_completed.json', required=False)
    _completed_pos_map = {}
    if _completed_pos_path and os.path.exists(_completed_pos_path):
        with open(_completed_pos_path, 'r', encoding='utf-8') as _cpf:
            for _cpe in json.load(_cpf):
                _completed_pos_map[_tlc(_cpe['lemma'])] = _cpe
        print(f"Loaded {len(_completed_pos_map):,} completed POS/attribute entries from {_completed_pos_path}.")

    for _w in sorted(_authority_set):
        if _w.lower() in ENGLISH_WORDS or _w in _BAD_DD_VARIANTS or _w.lower() in FALSE_NEGATIVE_STEMS:
            continue
        if _w not in _covered:
            # Check for a circumflex-spelling match in Zemberek
            _zem_match = _zem_by_stripped.get(_strip_hat(_w))
            if _zem_match and _tlc(_zem_match['lemma']) != _w:
                # Transfer POS + attributes from the Zemberek entry
                _pos  = _zem_match.get('pos', 'Noun')
                _attrs = list(_zem_match.get('attributes', []))
                # Remove Zemberek-internal flags that don't map to our system
                _attrs = [a for a in _attrs if a not in ('PronunciationGuessed', 'Ext', 'NoQuote')]
                if _pos == 'Verb':
                    pass  # keep Verb
                elif _pos not in ('Noun','Adjective','Adverb','Conjunction','Interjection',
                                  'Numeral','Pronoun','PostPositive','Determiner','Duplicator'):
                    _pos = 'Noun'
                
                # Merge TDK attributes if present
                _w_tdk_attrs = _tdk_morph_map.get(_tlc(_w), set())
                if _pos == 'Verb' and 'Voicing' in _w_tdk_attrs and _tlc(_w) not in _tdk_verb_voicing:
                    _w_tdk_attrs = set(_w_tdk_attrs)
                    _w_tdk_attrs.discard('Voicing')
                _attrs = list(set(_attrs) | _w_tdk_attrs)
                lexicon.append({'lemma': _w, 'pos': _pos, 'attributes': _attrs})
                _attrs_transferred += 1
            elif _tlc(_w) in _completed_pos_map:
                _cpe = _completed_pos_map[_tlc(_w)]
                _pos = _cpe.get('pos', 'Noun')
                _attrs = list(set(_cpe.get('attributes', [])) | _tdk_morph_map.get(_tlc(_w), set()))
                if _pos == 'Verb' and 'Voicing' in _attrs and _tlc(_w) not in _tdk_verb_voicing:
                    _attrs = [a for a in _attrs if a != 'Voicing']
                lexicon.append({'lemma': _w, 'pos': _pos, 'attributes': _attrs})
            else:
                _is_verb = _w.endswith(('mak', 'mek')) and _w not in _noun_ends_excl
                _attrs = list(_tdk_morph_map.get(_tlc(_w), []))
                if _is_verb and 'Voicing' in _attrs and _tlc(_w) not in _tdk_verb_voicing:
                    _attrs = [a for a in _attrs if a != 'Voicing']
                lexicon.append({'lemma': _w, 'pos': 'Verb' if _is_verb else 'Noun', 'attributes': _attrs})
            _tdk_added += 1
    print(f"Added {_tdk_added:,} TDK|DD-only entries ({_attrs_transferred} with transferred Zemberek attributes).")

    # Enhance existing Zemberek/custom entries with official TDK 2026 morphological attributes
    _tdk_enhanced_count = 0
    for _it in lexicon:
        _l_key = _tlc(_it.get('lemma', ''))
        if _l_key in _tdk_morph_map:
            _cur_attrs = set(_it.get('attributes', []))
            _tdk_attrs_to_add = _tdk_morph_map[_l_key] - _cur_attrs
            if _it.get('pos') == 'Verb' and 'Voicing' in _tdk_attrs_to_add and _l_key not in _tdk_verb_voicing:
                _tdk_attrs_to_add = set(_tdk_attrs_to_add)
                _tdk_attrs_to_add.discard('Voicing')
            if _tdk_attrs_to_add:
                _it['attributes'] = list(_cur_attrs | _tdk_attrs_to_add)
                _tdk_enhanced_count += 1
    print(f"Enhanced {_tdk_enhanced_count:,} existing lexicon entries with official TDK 2026 attributes.")

    # Zemberek also lists capitalized (name) variants of some words — e.g.
    # "Şecaat", "Şefaat", "Fesahat", "Rikkat" — as separate Noun entries.
    # Once lowercased they collide with the real word and, lacking the
    # inverse-harmony attribute, generate a spurious back-voiced twin
    # (şecaad, şefaad, fesahad, rikkad). Drop such capitalized duplicates;
    # proper nouns (pos='ProperNoun') are kept for the apostrophe logic, and
    # capitalized lemmas without a lowercase twin (Ingiltere, Bakü, ...) are
    # unaffected.
    _lc_lemmas = {_tlc(it.get('lemma', '')) for it in lexicon
                  if it.get('lemma') == _tlc(it.get('lemma', ''))}
    _dup_count = 0
    _kept = []
    for _it in lexicon:
        _l = _tlc(_it.get('lemma', ''))
        if (_it.get('pos') != 'ProperNoun'
                and _it.get('lemma') != _l
                and _l in _lc_lemmas):
            _dup_count += 1
            continue
        _kept.append(_it)
    if _dup_count:
        print(f"Dropped {_dup_count} capitalized duplicates colliding with lowercase lemmas.")
    lexicon = _kept

    # Propagate InverseHarmony across sibling non-Verb/non-ProperNoun entries
    # sharing the same lowercase lemma (unless explicitly forced back-harmony).
    _BACK_OVERRIDE_SET = {'emlak', 'istihraç', 'araz', 'turp', 'mısır', 'zanaat', 'portal'}
    _inv_harm_lemmas = {
        _tlc(it.get('lemma', ''))
        for it in lexicon
        if it.get('pos') not in ('Verb', 'ProperNoun')
        and 'InverseHarmony' in it.get('attributes', [])
        and _tlc(it.get('lemma', '')) not in _BACK_OVERRIDE_SET
    }
    for _it in lexicon:
        if _it.get('pos') not in ('Verb', 'ProperNoun') and _tlc(_it.get('lemma', '')) in _inv_harm_lemmas:
            if 'InverseHarmony' not in _it.get('attributes', []):
                _it.setdefault('attributes', []).append('InverseHarmony')

    # Lowercase lemmas that already have a non-Verb, non-ProperNoun entry in lexicon.
    # Their ProperNoun twins (e.g. Umut, Kanat, Servet, Saadet) must not emit
    # duplicate lowercase unvoiced flags (umut/102, kanat/1) onto the common noun;
    # proper_nouns_to_flag still attaches capitalized apostrophe forms via Case 1.
    _common_nominal_lc = {
        _tlc(it.get('lemma', ''))
        for it in lexicon
        if it.get('lemma')
        and it.get('lemma') == _tlc(it.get('lemma', ''))
        and it.get('pos') not in ('ProperNoun', 'Verb')
        and not (
            len(_tlc(it.get('lemma', ''))) <= 3
            and 'PronunciationGuessed' in it.get('attributes', [])
            and _tlc(it.get('lemma', '')) not in {'ay', 'çay', 'ray', 'çin', 'nil', 'rn', 'sir'}
        )
    }
    _proper_only_lc = {
        _tlc(it.get('lemma', ''))
        for it in (list(lexicon) + list(custom_entries))
        if isinstance(it, dict) and it.get('pos') == 'ProperNoun' and it.get('lemma')
    } - _common_nominal_lc

    for item in lexicon:
        lemma = item.get('lemma', '')
        if len(lemma) > 1 and lemma.isupper():
            ALL_CAPS_ABBREVS.add(lemma.replace('I', 'ı').replace('İ', 'i').lower())
    
    # We will define a set of flags for our paradigms:
    # 1: Back Vowel ending in Consonant (e.g., yol)
    # 2: Front Vowel ending in Consonant (e.g., gün)
    # 3: Back Vowel ending in Vowel (e.g., oda)
    # 4: Front Vowel ending in Vowel (e.g., kedi)
    # 5: Back Vowel ending in p/ç/t/k with Voicing (e.g., kitap -> kitab-)
    # 6: Front Vowel ending in p/ç/t/k with Voicing (e.g., ağaç -> ağac-)
    # 7: Back Vowel with Vowel Drop (e.g., akıl -> aklı)
    # 8: Front Vowel with Vowel Drop (e.g., şehir -> şehri)
    
    dic_entries = []
    voicing_map = {}
    
    # Create a mapping of custom lemmas to their custom pos and attributes
    custom_map = {_tlc(e['lemma']): e for e in custom_entries}
    
    for item in lexicon:
        orig_lemma = item['lemma']
        if _tlc(orig_lemma) in ('tl', "tl'lik"):
            lemma = 'TL' if _tlc(orig_lemma) == 'tl' else "TL'lik"
        elif orig_lemma == 'Atatürk':
            lemma = 'Atatürk'
        elif _tlc(orig_lemma) == 'bi':
            lemma = 'Bi'
        else:
            lemma = _tlc(orig_lemma)
            
        if 'kağıt' in lemma:
            lemma = lemma.replace('kağıt', 'kâğıt')
        
        # Override with custom entry if present and has matching POS.
        # An empty custom "attributes" list means "unspecified", not "strip all
        # morphology" — abbreviation entries that case-collide with a real word
        # (ant/ANT, bağ, haz, öz) would otherwise silently drop Voicing /
        # NoVoicing / Doubling and break their inflected forms.
        custom_item = custom_map.get(_tlc(lemma))
        if custom_item and custom_item['pos'] == item['pos']:
            pos = custom_item['pos']
            attrs = set(custom_item['attributes']) or set(item['attributes'])
        else:
            pos = item['pos']
            attrs = set(item['attributes'])

        if pos == 'ProperNoun' and _tlc(lemma) in _common_nominal_lc:
            continue
        
        # Skip abbreviations, punctuation, or single-character noise
        # Skip empty or single-character noise
        if not lemma or len(lemma.strip()) == 0:
            continue

        # A '/' inside a lemma would be read by Hunspell as the flag separator,
        # turning the rest of the word into garbage flags. Source lists should
        # already be expanded upstream; this is the last line of defence.
        if '/' in lemma:
            print(f"  Skipping malformed lemma containing '/': {lemma!r}")
            continue
        # Skip short (1-3 char) zemberek 'PronunciationGuessed' entries — they are
        # chemical element symbols / abbreviations that produce spurious inflected
        # forms which silently accept misspellings (false negatives).
        # Exception: meaningful Turkish words like 'ay', 'çay', 'ray', 'çin', 'nil'.
        PRONUNCIATION_GUESSED_ALLOWLIST = {'ay', 'çay', 'ray', 'çin', 'nil', 'rn', 'sir'}
        if (
            len(lemma) <= 3
            and 'PronunciationGuessed' in attrs
            and lemma.lower() not in PRONUNCIATION_GUESSED_ALLOWLIST
        ):
            continue

        if lemma.lower() in FALSE_NEGATIVE_STEMS:
            continue
            
        # Irregular word 'su' handling
        if lemma == 'su':
            dic_entries.append("su/3")
            dic_entries.append("suyum/2")
            dic_entries.append("suyun/2")
            dic_entries.append("suyu/113")
            dic_entries.append("suyumuz/2")
            dic_entries.append("suyunuz/2")
            dic_entries.append("sular/1")
            dic_entries.append("sularım/1")
            dic_entries.append("suların/1")
            dic_entries.append("suları/1")
            dic_entries.append("sularımız/1")
            dic_entries.append("sularınız/1")
            continue
 
        # Force common abbreviations to lowercase for optimal Hunspell case matching
        common_abbrevs = {'km', 'abd', 'örn', 'örn.', 'dr', 'dna', 'prof', 'x', 'mö', 'ms', 'sf', 'cm', 'kg', 'vb', 'bkz', 'm', 'g', 'b', 'mm', 'ml', 'gps', 'uuı', 'uv', 'bbc', 'vr', 'eeg', 'yz', 'sscb', 'esa', 'rfid', 'dehb', 'mit', 'ngc', 'hiv', 'sls', 'atp', 'cern', 'iq', 'vb.', 't.c.'}
        if lemma.lower() in common_abbrevs:
            lemma = lemma.lower()
            
        EXACT_NON_VERB_MAK_NOUNS = {
            'etliekmek', 'serçeparmak', 'adsızparmak', 'akparmak', 'altıparmak',
            'başparmak', 'beşparmak', 'onikiparmak', 'işaretparmak', 'ortaparmak',
            'yüzükparmak', 'öndamak', 'ön damak', 'artdamak', 'sertdamak', 'şipdamak',
            'başyemek', 'sulu yemek', 'elmek', 'sümek', 'çimek',
            'ahmak', 'çomak', 'madımak', 'tutamak', 'başmak',
            'parmak', 'ırmak', 'tokmak', 'yaşmak', 'basamak', 'mercimek',
            'damak', 'hamak', 'sumak', 'kaçamak', 'kuymak', 'ramak', 'somak', 'tomak', 'yamak',
            'kızılırmak', 'yeşilırmak', 'güroymak', 'mamak', 'pomak', 'yesemek',
        }
        noun_endings = (
            'parmak', 'ırmak', 'ekmek', 'yemek', 'çakmak', 'tokmak', 'yaşmak',
            'kaymak', 'ilmek', 'basamak', 'mercimek', 'damak', 'yumak', 'oymak',
            'yamak', 'hamak', 'sumak', 'kaçamak', 'kuymak', 'ramak', 'somak', 'tomak', 'emek',
            'ahmak', 'çomak', 'madımak', 'tutamak', 'başmak'
        )
        _is_cap_non_derived_verb = (
            pos == 'ProperNoun'
            or (orig_lemma != _tlc(orig_lemma) and not lemma.endswith(('laştırmak', 'leştirmek', 'laşmak', 'leşmek')))
        )
        if _tlc(lemma) in EXACT_NON_VERB_MAK_NOUNS:
            if pos != 'ProperNoun' and orig_lemma == _tlc(orig_lemma):
                pos = 'Noun'
                attrs.add('Voicing')
                attrs.discard('NoVoicing')
            elif pos == 'Verb':
                pos = 'ProperNoun'
        elif (
            lemma.endswith(('mak', 'mek'))
            and not _is_cap_non_derived_verb
            and (
                pos not in ('Noun', 'Adjective')
                or not lemma.endswith(noun_endings)
                or lemma.endswith(('lanmak', 'lenmek', 'laşmak', 'leşmek', 'tırmak', 'tirmek', 'ılmak', 'ilmek', 'ulmak', 'ülmek', 'ınmak', 'inmek', 'unmak', 'ünmek'))
            )
        ):
            pos = 'Verb'
            
        # Force Noun POS and Voicing for any lemma ending in lık/lik/luk/lük
        if lemma.endswith(('lık', 'lik', 'luk', 'lük')):
            pos = 'Noun'
            attrs.add('Voicing')
            if 'NoVoicing' in attrs:
                attrs.discard('NoVoicing')
            if 'LastVowelDrop' in attrs:
                attrs.discard('LastVowelDrop')
            
        # Force Noun POS for any lemma ending in ıcı/ici/ucu/ücü (Deverbal Agent Nouns)
        if lemma.endswith(('ıcı', 'ici', 'ucu', 'ücü')):
            pos = 'Noun'
            
        if lemma == 'sahi':
            pos = 'Adverb'
            
        # Force Noun POS for any lemma ending in ış/iş/uş/üş that does not end in mak/mek (Deverbal Action Nouns)
        if lemma.endswith(('ış', 'iş', 'uş', 'üş')) and not lemma.endswith(('mak', 'mek')):
            pos = 'Noun'
            
        if lemma.endswith('etmek') and lemma != 'etmek':
            pos = 'Verb'
            
        # Determine vowel harmony
        back = is_back_vowel(lemma)
        if lemma.lower() in ('vb.', 't.c.'):
            back = False
        if lemma.lower() in ('online', 'offline', 'server', 'wifi', 'wi-fi', 'wi', 'fi'):
            back = True
        # A few Arabic borrowings that Zemberek tags as inverse-harmony actually
        # take back suffixes in standard Turkish (TDK): emlak -> "emlakçı",
        # istihraç -> "maden istihracı", zanaat -> "zanaatı", "zanaatıyla".
        # Force back harmony for them, and mark emlak/zanaat NoVoicing (keeps final consonant: "emlaka", "zanaatı").
        if lemma.lower() in ('emlak', 'istihraç', 'araz', 'turp', 'mısır', 'zanaat'):
            attrs.discard('InverseHarmony')
            attrs.discard('LastVowelFrontal')
            attrs.discard('FrontVowelHarmony')
            if lemma.lower() in ('emlak', 'zanaat'):
                attrs.add('NoVoicing')

        # Check Zemberek vowel exceptions
        if pos != 'Verb' and not lemma.endswith(('leşmek', 'laşmak', 'leşme', 'laşma', 'lik', 'lık', 'luk', 'lük', 'ci', 'cı', 'cu', 'cü', 'cilik', 'cılık', 'suz', 'süz', 'siz', 'suzluk', 'süzlük', 'sizlik')):
            if 'LastVowelFrontal' in attrs or 'FrontVowelHarmony' in attrs or 'InverseHarmony' in attrs:
                back = False
            
        # Inverse harmony overrides
        inverse_harmony_words = {
            'kalp', 'saat', 'harf', 'rol', 'alkol', 'hâl', 'hal', 'metal', 'normal', 'ideal',
            'gol', 'kontrol', 'petrol', 'sembol', 'şefkat', 'dikkat', 'polifenol', 'flavanol',
            'kortizol', 'istirahat', 'istimlak', 'istimlâk', 'tatil', 'varil',
            'kanaat', 'iştirak', 'itaat', 'efdal'
        }
        if lemma.lower() in inverse_harmony_words or (pos != 'Verb' and (lemma.lower().endswith('âl') or lemma.lower().endswith('ûl'))):
            back = False

        # Inverse-harmony stems keep a back last vowel but take front suffixes.
        # The -lI derivation suffix is chosen by orthographic conditions, so for
        # these stems the regular LI block only yields the back form ("kontrollu",
        # not "kontrollü"). Mark them with numeric flag 91, which migrate_dictionary
        # expands to the front-only LF derivation flag (see gen_deriv_li2).
        inverse_harmony = (not back) and (get_last_vowel(lemma) or '') in 'aıouâû'

        vowel_end = ends_with_vowel(lemma)
        if lemma.lower() in ('vb.', 't.c.', 'dvd', 'sarkozy'):
            vowel_end = True
            back = False
        if lemma.lower() in ('online', 'offline', 'wifi', 'wi-fi', 'wi', 'fi'):
            vowel_end = False
        
        # Check voicing attributes
        is_proper_non_derived = (
            pos == 'ProperNoun'
            or (orig_lemma != _tlc(orig_lemma) and _tlc(orig_lemma) in _proper_only_lc)
        ) and not lemma.endswith(('lık', 'lik', 'luk', 'lük'))
        voicing = False
        if lemma[-1] in 'pçtkg' and not is_proper_non_derived:
            # Count vowels to check if multi-syllable
            all_vowel_chars = 'aeıioöuüâîûAEIİOÖUÜÂÎÛ'
            num_vowels = sum(1 for c in lemma if c in all_vowel_chars)
            # Voicing applies when explicitly marked (Voicing/VoicingOpt/
            # VoicingSelf), to multi-syllable stems, or to a few manual
            # exceptions. Inverse-harmony borrowings (Arabic -at/-ak/-kat and
            # friends) keep their final consonant even when polysyllabic
            # (emlak -> emlaki, istirahat -> istirahati, idrak -> idraki), so
            # the multi-syllable heuristic is skipped for them; only stems with
            # an explicit Voicing attribute (kalp -> kalbi, harp -> harbi,
            # vaat -> vaadi) voice.
            if 'Voicing' in attrs or 'VoicingOpt' in attrs or 'VoicingSelf' in attrs or (not inverse_harmony and num_vowels >= 2) or lemma in ['asteroit', 'steroit', 'eşlik', 'karbondioksit']:
                # Exclude explicitly marked NoVoicing and a few manual exceptions
                if ('NoVoicing' not in attrs or lemma in ['eşlik', 'karbondioksit']) and lemma not in ['dikkat', 'sepet', 'paket', 'bilet', 'kaset', 'anket', 'davet', 'menfaat', 'kübit', 'kuark', 'transkript', 'tilavet']:
                    voicing = True
        if lemma.lower() == 'güç' and not is_proper_non_derived:
            voicing = True
            attrs.discard('NoVoicing')
            attrs.add('Voicing')
        
        voicing_map[lemma.lower()] = voicing
        # Check vowel drop attributes
        VOWEL_DROP_ADDITIONS = {
            'mühür', 'hısım', 'atıf', 'koyun', 'kayın', 'kabız', 'ıtır', 'fülüs',
            'aşir', 'fehim', 'nesih', 'rekiz', 'buğuz', 'büyükşehir', 'açıkağız',
            'sarıağız', 'kababurun', 'kepçeburun', 'metcezir', 'bedasıl', 'sılayırahim',
            'rehin', 'anafikir'
        }
        if lemma in ['ağız'] or lemma.lower() in VOWEL_DROP_ADDITIONS:
            attrs.add('LastVowelDrop')
        if lemma.lower() in ('asım', 'mısır', 'varil', 'tatil', 'gönderim', 'zehir'):
            attrs.discard('LastVowelDrop')
        if lemma.lower() in ('araz', 'turp', 'mısır', 'zanaat'):
            attrs.discard('InverseHarmony')
            attrs.discard('LastVowelFrontal')
            attrs.discard('FrontVowelHarmony')
        is_cik_ending = lemma.endswith(('cık', 'cik', 'cuk', 'cük', 'çık', 'çik', 'çuk', 'çük'))
        vowel_drop = 'LastVowelDrop' in attrs and not vowel_end and not is_cik_ending
        
        # Assign Flag
        flag = None
        if lemma == 'birbiri':
            flag = "14"
        elif lemma.lower() == 'dvd':
            flag = "4"
        elif lemma.lower() in ('sarkozy', 'kentkart'):
            flag = "1"
        elif pos in ['Noun', 'ProperNoun', 'Adjective', 'Adverb', 'Numeral', 'Pronoun', 'Determiner']:
            is_doubling = 'Doubling' in attrs
            if is_doubling:
                flag = "18" if back else "19"
            elif 'CompoundP3sg' in attrs and vowel_end and lemma and lemma[-1] in 'ıiuü':
                flag = "13" if back else "14"
            elif vowel_drop:
                flag = "7" if back else "8"
            elif voicing:
                voiced_stem = get_voiced_stem(lemma)
                if voiced_stem and voiced_stem != lemma:
                    flag = "5" if back else "6"
                else:
                    voicing = False
                    if vowel_end:
                        flag = "3" if back else "4"
                    else:
                        flag = "1" if back else "2"
            else:
                if vowel_end:
                    flag = "3" if back else "4"
                else:
                    flag = "1" if back else "2"
        elif pos == 'Verb':
            voicing = 'Voicing' in attrs
            # Determine if stem ends in a vowel before stripping mak/mek
            root = lemma[:-3] if lemma.endswith(('mak', 'mek')) else lemma
            vowel_end = ends_with_vowel(root)
            
            # Voicing only applies if the root ends in 't' (Turkish verbs only voice t -> d, never p, ç, k)
            is_voicing_stem = voicing and len(root) > 0 and root[-1] == 't'
            
            if lemma in ['demek', 'yemek']:
                flag = "17"
            elif is_voicing_stem:
                flag = "15" if back else "16"
            elif vowel_end:
                flag = "11" if back else "12"
            else:
                all_vowels = 'aeıioöuüâîûAEIİOÖUÜÂÎÛ'
                num_vowels = sum(1 for c in root if c in all_vowels)
                aorist_i_exceptions = {
                    'al', 'bil', 'bul', 'dur', 'gel', 'gör', 'kal', 'ol', 'öl', 'san', 'var', 'ver', 'vur', 'yen'
                }
                
                if root.endswith(('ayaz', 'eyaz')):
                    is_aorist_a = True
                    is_aorist_i = False
                elif 'Aorist_A' in attrs:
                    is_aorist_a = True
                    is_aorist_i = False
                elif 'Aorist_I' in attrs:
                    is_aorist_i = True
                    is_aorist_a = False
                else:
                    is_aorist_i = (num_vowels > 1) or (root in aorist_i_exceptions)
                    is_aorist_a = (num_vowels == 1 and root not in aorist_i_exceptions)
                
                general_flag = "9" if back else "10"
                if root == 'yen':
                    flag = general_flag + ",22,23"
                elif is_aorist_i and not is_aorist_a:
                    flag = general_flag + "," + ("21" if back else "23") # VB, wi or VF, wj (or VR, wu / VG, wh)
                elif is_aorist_a and not is_aorist_i:
                    flag = general_flag + "," + ("20" if back else "22") # VB, wa or VF, we (or VR, wr / VG, wg)
                elif is_aorist_i:
                    flag = general_flag + "," + ("21" if back else "23")
                else:
                    flag = general_flag + "," + ("20" if back else "22")
        elif pos == 'Question':
            flag = "3" if back else "4"
            
        if flag:
            # Determine if last vowel is rounded
            target_word = lemma
            if pos == 'Verb':
                target_word = lemma[:-3] if lemma.endswith(('mak', 'mek')) else lemma
            
            # For vowel-ending verb stems, we check the vowel before the final vowel to determine rounding
            if pos == 'Verb' and ends_with_vowel(target_word) and len(target_word) > 1:
                stem_before_vowel = target_word[:-1]
                last_v = get_last_vowel(stem_before_vowel)
                if not last_v:
                    last_v = get_last_vowel(target_word)
            else:
                last_v = get_last_vowel(target_word)
                
            is_rounded = bool(last_v and last_v in 'oöuüû')
            if inverse_harmony or not back:
                if last_v and last_v in 'oöuüû' and back:
                    is_rounded = True
                elif not back:
                    is_rounded = bool(last_v and (last_v in 'oöuüû' if pos == 'Verb' else last_v in 'öü'))
            
            target_flags = []
            for f in flag.split(','):
                if f in ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13", "14", "15", "16", "18", "19", "20", "21", "22", "23"] and is_rounded:
                    target_flags.append(str(int(f) + 100))
                else:
                    target_flags.append(f)
            flag = ",".join(target_flags)
                
            PREFIXABLE_STEMS = {
                'saniye', 'dakika', 'saat', 'gün', 'yıl', 'bayt', 'bit', 'gram', 'metre', 'volt', 'amper',
                'hertz', 'litre', 'watt', 'vat', 'piksel', 'kalori', 'madde', 'parçacık', 'aktif', 'kontrol',
                'virüs', 'saldırı', 'güvenlik', 'teknoloji', 'bilim', 'bilimci', 'yönelim', 'tür',
                'hücre', 'dalga', 'işlemci', 'çip', 'yapı', 'plastik', 'baskı', 'alerjen', 'inflamatuvar',
                'enflamatuvar', 'depresan', 'immün', 'dejeneratif', 'baskılayıcı', 'yazıcı', 'oksidan', 'transmiter', 'transmitter',
                'kütle', 'mikrobiyal'
            }
            TEMPORAL_KI_STEMS = {
                'akşam', 'sabah', 'öğle', 'gece', 'dün', 'bugün', 'yarın', 'şimdi', 'demin', 'önce', 'sonra',
                'yıl', 'gün', 'ay', 'zaman', 'asır', 'çağ', 'devir', 'mevsim', 'bahar', 'yaz', 'güz', 'kış',
                'erken', 'geç', 'evvel', 'kadar', 'öbür', 'sene', 'hafta', 'sezon'
            }
            if lemma.lower() in PREFIXABLE_STEMS:
                flag = f"{flag},90"
            if inverse_harmony:
                flag = f"{flag},91"
            if lemma.lower() in TEMPORAL_KI_STEMS:
                if lemma.lower() in {'dün', 'bugün', 'gün'}:
                    flag = f"{flag},K2"
                else:
                    flag = f"{flag},K1"
                
            dic_entries.append(f"{lemma}/{flag}")
            if (voicing or lemma.lower() in DUAL_VOICING_NOUNS) and pos != 'Verb' and not is_proper_non_derived:
                voiced_stem = get_voiced_stem(lemma)
                if voiced_stem and voiced_stem != lemma:
                    v_flag = "105" if flag == "101" else ("5" if flag == "1" else flag)
                    dic_entries.append(f"{voiced_stem}/{v_flag},NE,only_vowel")
            if vowel_drop and pos != 'Verb' and len(lemma) >= 3:
                dropped_stem = lemma[:-2] + lemma[-1]
                if dropped_stem and dropped_stem != lemma:
                    dic_entries.append(f"{dropped_stem}/{flag},NE,only_vowel")
                    if voicing:
                        v_dropped = get_voiced_stem(dropped_stem)
                        if v_dropped and v_dropped != dropped_stem:
                            dic_entries.append(f"{v_dropped}/{flag},NE,only_vowel")
        else:
            dic_entries.append(lemma)
            
    print(f"Mapped {len(dic_entries)} dictionary entries.")

    # -----------------------------------------------------------------------
    # Proper-noun apostrophe-suffix flag injection
    # -----------------------------------------------------------------------
    # The proper noun flags (pBN/pBL/pBR … pFN/pFL …) are defined in
    # generate_grammar_rules.py but were never referenced in the .dic.
    # We inject them here by appending the correct family chain to every
    # entry that represents a proper noun stored in lowercase.
    #
    # Family selection is based on the last vowel of the lemma:
    #   a / ı  ->  pB  (back-unrounded:  'ın, 'da, 'dan, 'a  …)
    #   o / u  ->  pO  (back-rounded:    'un, 'da, 'dan, 'a  …)
    #   e / i  ->  pF  (front-unrounded: 'in, 'de, 'den, 'e  …)
    #   ö / ü  ->  pU  (front-rounded:   'ün, 'de, 'den, 'e  …)
    # No vowel (e.g. 'mm') defaults to back-unrounded (pB).
    #
    # Each family exposes 8 sub-flags: N L R Y A I P C
    # (genitive, locative, ablative, dative, accusative, instrumental,
    #  3sg-possessive, copula)
    PROPER_HARMONY = {
        'a': 'pB', 'ı': 'pB', 'â': 'pB',
        'o': 'pO', 'u': 'pO', 'û': 'pO',
        'e': 'pF', 'i': 'pF', 'î': 'pF',
        'ö': 'pU', 'ü': 'pU',
    }
    PROPER_SUB_FLAGS = list('NLRYAIPC')

    # Map of lemma -> proper-noun flag prefix (overrides auto-detection)
    # Add entries here whenever a word needs an explicit override.
    PROPER_NOUN_OVERRIDES: dict[str, str] = {
        # --- Back-unrounded (a/ı) ---
        'ankara':      'pB',
        'diyarbakır':  'pB',
        'yunanistan':  'pB',
        'havalimanı':  'pB',
        'havaalanı':   'pB',
        'cumhurbaşkanı': 'pB',
        'adnan':       'pB',
        'esenboğa':    'pB',
        'sabiha':      'pB',
        'irlanda':     'pB',
        'izlanda':     'pB',
        'iskoçya':     'pB',
        'ocak':        'pB',
        'şubat':       'pB',
        'mart':        'pB',
        'nisan':       'pB',
        'mayıs':       'pB',
        'haziran':     'pB',
        'kasım':       'pB',
        'aralık':      'pB',
        'bakanlık':    'pB',
        'bakanlığı':   'pB',
        'başkanlık':   'pB',
        'başkanlığı':  'pB',
        'kaymakamlık': 'pB',
        'kaymakamlığı':'pB',
        'vakıf':       'pB',
        'vakfı':       'pB',
        'oda':         'pB',
        'odası':       'pB',
        'saray':       'pB',
        'sarayı':      'pB',
        'sokak':       'pB',
        'sokağı':      'pB',
        'meydan':      'pB',
        'meydanı':     'pB',
        'park':        'pB',
        'parkı':       'pB',
        'dağ':         'pB',
        'dağı':        'pB',
        'ada':         'pB',
        'adası':       'pB',
        'almanya':     'pB',
        'fransa':      'pB',
        'italya':      'pB',
        'ispanya':     'pB',
        'japonya':     'pB',
        'rusya':       'pB',
        'brezilya':    'pB',
        'meksika':     'pB',
        'hollanda':    'pB',
        'belçika':     'pB',
        'avusturya':   'pB',
        'hindistan':   'pB',
        'avustralya':  'pB',
        'kanada':      'pB',
        'danimarka':   'pB',
        'finlandiya':  'pB',
        'polonya':     'pB',
        'romanya':     'pB',
        'bulgaristan': 'pB',
        'sırbistan':   'pB',
        'hırvatistan': 'pB',
        'macaristan':  'pB',
        'slovakya':    'pB',
        'çekya':       'pB',
        'ukrayna':     'pB',
        'gürcistan':   'pB',
        'ermenistan':  'pB',
        'azerbaycan':  'pB',
        'kazakistan':  'pB',
        'özbekistan':  'pB',
        'irak':        'pB',
        'iran':        'pB',
        'mısır':       'pB',
        'fas':         'pB',
        'kenya':       'pB',
        'nijerya':     'pB',
        'etyopya':     'pB',
        'etiopya':     'pB',
        'antalya':     'pB',
        'bursa':       'pB',
        'adana':       'pB',
        'konya':       'pB',
        'adapazarı':   'pB',
        'malatya':     'pB',
        'van':         'pB',
        'batman':      'pB',
        'şanlıurfa':   'pB',
        'hatay':       'pB',
        'manisa':      'pB',
        'tekirdağ':    'pB',
        'muğla':       'pB',
        'kahramanmaraş': 'pB',
        'londra':      'pB',
        'moskova':     'pB',
        'roma':        'pB',
        'amsterdam':   'pB',
        'viyana':      'pB',
        'atina':       'pB',
        'kopenhag':    'pB',
        'varşova':     'pB',
        'prag':        'pB',
        'belgrad':     'pB',
        'sofya':       'pB',
        'new york':    'pB',
        'newyork':     'pB',

        # --- Back-rounded (o/u) ---
        'istanbul':    'pO',
        'temmuz':      'pO',
        'ağustos':     'pO',
        'okul':        'pO',
        'okulu':       'pO',
        'tiyatro':     'pO',
        'tiyatrosu':   'pO',
        'okyanus':     'pO',
        'okyanusu':    'pO',
        'anadolu':     'pO',
        'trabzon':     'pO',
        'ordu':        'pO',
        'samsun':      'pO',
        'erzurum':     'pO',
        'tunus':       'pO',
        'lizbon':      'pO',
        'stockholm':   'pO',
        'oslo':        'pO',
        'tokyo':       'pO',
        'seul':        'pO',
        'washington':  'pO',
        'toronto':     'pO',

        # --- Front-unrounded (e/i) ---
        'türkiye':     'pF',
        'şii':         'pF',
        'galler':      'pF',
        'isviçre':     'pF',
        'ekim':        'pF',
        'üniversite':  'pF',
        'üniversitesi':'pF',
        'fakülte':     'pF',
        'fakültesi':   'pF',
        'lise':        'pF',
        'lisesi':      'pF',
        'kolej':       'pF',
        'koleji':      'pF',
        'hastane':     'pF',
        'hastanesi':   'pF',
        'belediye':    'pF',
        'belediyesi':  'pF',
        'valilik':     'pF',
        'valiliği':    'pF',
        'dernek':      'pF',
        'derneği':     'pF',
        'birlik':      'pF',
        'birliği':     'pF',
        'müze':        'pF',
        'müzesi':      'pF',
        'kütüphane':   'pF',
        'kütüphanesi': 'pF',
        'cadde':       'pF',
        'caddesi':     'pF',
        'nehir':       'pF',
        'nehri':       'pF',
        'deniz':       'pF',
        'denizi':      'pF',
        'körfez':      'pF',
        'körfezi':     'pF',
        'izmir':       'pF',
        'edirne':      'pF',
        'ingiltere':   'pF',
        'yandex':      'pF',
        'maps':        'pF',
        'navi':        'pF',
        'gökçen':      'pF',
        'menderes':    'pF',
        'merkez':      'pF',
        'sahne':       'pF',
        'merkezi':     'pF',
        'sahnesi':     'pF',
        'portekiz':    'pF',
        'çin':         'pF',
        'arjantin':    'pF',
        'norveç':      'pF',
        'isveç':       'pF',
        'suriye':      'pF',
        'cezayir':     'pF',
        'gaziantep':   'pF',
        'kayseri':     'pF',
        'mersin':      'pF',
        'eskişehir':   'pF',
        'denizli':     'pF',
        'kocaeli':     'pF',
        'balıkesir':   'pF',
        'berlin':      'pF',
        'paris':       'pF',
        'madrid':      'pF',
        'brüksel':     'pF',
        'helsinki':    'pF',
        'budapeşte':   'pF',
        'bükreş':      'pF',
        'kiev':        'pF',
        'tiflis':      'pF',
        'taşkent':     'pF',
        'pekin':       'pF',
        'mumbai':      'pF',
        'dubai':       'pF',
        'kahire':      'pF',
        'tl':          'pF',
        'kemal':       'pF',

        # --- Front-rounded (ö/ü) ---
        'bakü':        'pU',
        'atatürk':     'pU',
        'eylül':       'pU',
        'enstitü':     'pU',
        'enstitüsü':   'pU',
        'müdürlük':    'pU',
        'müdürlüğü':   'pU',
        'kulüp':       'pU',
        'kulübü':      'pU',
        'köprü':       'pU',
        'köprüsü':     'pU',
        'göl':         'pU',
        'gölü':        'pU',

        # Abbreviations/units: no vowel -> back-unrounded by convention
        'mm':        'pB',
        'cm':        'pB',
        'km':        'pF',  # Pronounced 'kay-me' / 'kilometre' -> front vowel harmony
        'kg':        'pB',
        'abd':       'pF',  # 'a-be-de' -> front vowel harmony
        'dna':       'pB',  # 'de-ne-a' -> back vowel harmony
        'sibirya':   'pB',
        'himalayalar': 'pB',
        'dünya':     'pB',
        'zelanda':   'pB',
        'alaska':    'pB',
        'atlantik':  'pF',
        'paralimpik': 'pF',
        'seddi':     'pF',
        'kutbu':     'pO',
        'dağları':   'pB',
        'bahamalar': 'pB',
        'neandertal': 'pF',
        'pers':      'pF',
        'burnu':     'pO',
        'üssü':      'pU',
        'amerika birleşik devletleri': 'pF',
        'devletleri': 'pF',
        'ml': 'pF',
        'spacex': 'pF',
        'chatgpt': 'pF',
        'openai': 'pF',
        'playstation': 'pF',
        'deepmind': 'pF',
        'anthropic': 'pF',
        'midjourney': 'pF',
        'github': 'pF',
        'gitlab': 'pF',
        'tiktok': 'pF',
        'youtube': 'pF',
        'seaorbiter': 'pF',
        'palantir': 'pF',
        'bytedance': 'pF',
        'whatsapp': 'pB',
        'linkedin': 'pF',
    }

    # Collect all nouns from lexicon to apply proper noun suffix + KC rules
    noun_lemmas = set()
    for item in lexicon:
        if item.get('pos') == 'Noun':
            noun_lemmas.add(item['lemma'].replace('I', 'ı').replace('İ', 'i').lower())

    # Every lemma that also exists as an ordinary (non-proper) word, across all
    # parts of speech. An uppercase abbreviation may case-fold onto a real
    # lowercase word (AKUT/akut "acute", RAM/ram, FM/fm, SEK/sek); without this
    # the lowercase form is silently replaced by the abbreviation and stops
    # being recognised. noun_lemmas alone misses Adjective/Adverb/Interjection.
    common_lemmas = set()
    for item in lexicon:
        if item.get('pos') != 'ProperNoun' and item.get('lemma'):
            common_lemmas.add(item['lemma'].replace('I', 'ı').replace('İ', 'i').lower())

    # Words that should get proper-noun suffix flags.
    proper_nouns_to_flag: set[str] = set(PROPER_NOUN_OVERRIDES.keys())
    proper_nouns_attrs_map: dict[str, set] = {}
    for item in lexicon:
        if item.get('pos') == 'ProperNoun':
            lk = item['lemma'].replace('I', 'ı').replace('İ', 'i').lower()
            proper_nouns_to_flag.add(lk)
            proper_nouns_attrs_map[lk] = set(item.get('attributes', []))

    for item in custom_entries:
        if isinstance(item, dict) and item.get('pos') == 'ProperNoun':
            lk = item['lemma'].replace('I', 'ı').replace('İ', 'i').lower()
            proper_nouns_to_flag.add(lk)
            proper_nouns_attrs_map[lk] = set(item.get('attributes', []))

    def _proper_flag_for(lemma_lower: str, attrs: set = None) -> str:
        if attrs and 'InverseHarmony' in attrs:
            return 'pF'
        if lemma_lower in PROPER_NOUN_OVERRIDES:
            return PROPER_NOUN_OVERRIDES[lemma_lower]
        # Turkish consonant-only abbreviations (e.g. TDK, TBMM, TRT, SGK, BDDK, THY, TSK, CHP, MHP, AKP, MİT, LGS, YKS)
        has_vowels = any(c in 'aeıioöuüâîû' for c in lemma_lower)
        if not has_vowels:
            return 'pF'  # Turkish letters are read with 'e' (te-de-ke, se-ge-ke, te-re-te, etc.)
        lv = get_last_vowel(lemma_lower)
        return PROPER_HARMONY.get(lv, 'pB')  # default back-unrounded

    _lowercase_proper_keep = (
        {_tlc(c) for c in _COMPOUND_SET}
        | {_tlc(a.get('lemma', '').strip()) for a in abbrev_list if a.get('lemma', '').strip().islower()}
        | {_tlc(n.get('lemma', '').strip()) for n in names_list if n.get('lemma', '').strip().islower()}
    )

    # Rebuild dic_entries, enforcing capitalization with KEEPCASE (KC)
    new_dic_entries = []
    seen_overrides = set()


    for entry in dic_entries:
        if not entry or not entry.strip():
            continue
        if '/' in entry:
            lemma_part, flags_part = entry.split('/', 1)
        else:
            lemma_part, flags_part = entry, ''

        if not lemma_part or not lemma_part.strip():
            continue

        if 'only_vowel' in flags_part:
            new_dic_entries.append(entry)
            continue

        lkey = _tlc(lemma_part)
        if lkey in FALSE_NEGATIVE_STEMS:
            continue

        if lkey == 't.c.':
            new_dic_entries.append("T.C./KC")
            continue

        # Dotted abbreviations, superscripts, and apostrophe-bearing lemmas never take apostrophe proper-noun flags
        if lkey.endswith('.') or "'" in lkey or any(c in SUPERSCRIPT_DIGITS for c in lkey):
            if lkey in proper_nouns_to_flag and "'" not in lkey:
                cap_lemma = capitalize_word(lkey, lkey)
                new_dic_entries.append(f"{cap_lemma}/KC")
            else:
                new_dic_entries.append(lemma_part)
            continue

        # Case 1: Word is a proper noun (e.g. Ankara, TDK, Atatürk, or overrides like Temmuz, İrlanda)
        if lkey in proper_nouns_to_flag:
            non_derived_exceptions = {'fenerbahçe', 'bahçe', 'paşabahçe', 'dolmabahçe', 'gülbahçe', 'karabağ', 'karadağ', 'akça', 'gökçe', 'gülce', 'selçuklu', 'osmanlı', 'türkiye'}
            is_derived_proper = (
                lkey not in non_derived_exceptions 
                and lkey not in PROPER_NOUN_OVERRIDES 
                and (
                    lkey.endswith(('lı', 'li', 'lu', 'lü', 'lık', 'lik', 'luk', 'lük'))
                    or lkey in {'türkçe', 'ingilizce', 'almanca', 'fransızca', 'rusça', 'arapça', 'farsça', 'çince', 'japonca', 'italyanca', 'ispanyolca', 'yunanca', 'kürtçe', 'sırpça', 'lehçe', 'çekçe', 'flemenkçe', 'bulgarca', 'rumence', 'ibranice', 'korece', 'osmanlıca', 'uygurca', 'kazakça', 'özbekçe', 'tatarca', 'azerice'}
                )
            )
            if is_derived_proper:
                # Derived proper noun (e.g. Türkçe, Ankaralı, Türklük): takes standard case flags WITHOUT apostrophes
                cap_lemma = capitalize_word(lkey, lkey)
                new_entry = f"{cap_lemma}/{flags_part},KC" if flags_part else f"{cap_lemma}/KC"
                new_dic_entries.append(new_entry)
            else:
                item_attrs = proper_nouns_attrs_map.get(lkey, set())
                pfx = _proper_flag_for(lkey, item_attrs)
                proper_flags = ','.join(f'{pfx}{s}' for s in PROPER_SUB_FLAGS)
                # For lowercase abbreviations/units (like km, cm, mm, kg, gr, ml, mg, dl, cl), keep them lowercase and add proper noun flags
                if lkey in {'km', 'cm', 'mm', 'kg', 'gr', 'ml', 'mg', 'dl', 'cl'}:
                    new_entry = f"{lkey}/{proper_flags}"
                    new_dic_entries.append(new_entry)
                else:
                    cap_lemma = capitalize_word(lkey, lkey)
                    # Rebuild entry as capitalized with proper noun flags
                    if flags_part:
                        new_entry = f"{cap_lemma}/{flags_part},{proper_flags}"
                    else:
                        new_entry = f"{cap_lemma}/{proper_flags}"
                    new_dic_entries.append(new_entry)
            
            if lkey in PROPER_NOUN_OVERRIDES:
                seen_overrides.add(lkey)
            
            if lkey not in {'km', 'cm', 'mm', 'kg', 'gr', 'ml', 'mg', 'dl', 'cl', 'şii'}:
                new_dic_entries.append(f"{lkey}/{flags_part}" if flags_part else lkey)

        # Case 2: Word is a common noun (only attach proper-noun flags if it is a compound title/abbrev/name)
        elif lkey in noun_lemmas and lkey in _lowercase_proper_keep:
            item_attrs = proper_nouns_attrs_map.get(lkey, set())
            pfx = _proper_flag_for(lkey, item_attrs)
            proper_flags = ','.join(f'{pfx}{s}' for s in PROPER_SUB_FLAGS)
            if flags_part:
                new_dic_entries.append(f"{lkey}/{flags_part},{proper_flags}")
            else:
                new_dic_entries.append(f"{lkey}/{proper_flags}")

        # Case 3: Other POS (verbs, adjectives, etc.) — leave as-is
        else:
            new_dic_entries.append(entry)

    # Inject missing overrides directly as capitalized stems with KC
    for key, pfx in PROPER_NOUN_OVERRIDES.items():
        if key not in seen_overrides:
            extra = ','.join(f'{pfx}{s}' for s in PROPER_SUB_FLAGS)
            cap_key = capitalize_word(key, key)
            new_dic_entries.append(f"{cap_key}/{extra},KC")

    dic_entries = new_dic_entries
    print(f"Injected proper-noun flags into {sum(1 for e in dic_entries if any(f'p{x}N' in e for x in 'BOFU'))} entries.")

    print("Writing tr.dic...")
    with open(os.path.join(base_dir, 'tr.dic'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(f"{len(dic_entries)}\n")
        for entry in dic_entries:
            f.write(f"{entry}\n")
            
    # Write tr.aff by calling our generator script
    print("Calling generate_grammar_rules.py to generate baseline rules...")
    from generate_grammar_rules import generate_grammar
    generate_grammar()
    
    # Now remap tr.aff in-place to FLAG UTF-8
    print("Remapping rules to FLAG UTF-8 and writing to tr.aff...")
    with open(os.path.join(base_dir, 'tr.aff'), 'r', encoding='utf-8') as f:
        content = f.read()
        
    content = content.replace("FLAG long", "FLAG UTF-8")
    if "NEEDAFFIX NE" in content:
        content = content.replace("NEEDAFFIX NE", f"NEEDAFFIX {LONG_TO_UTF8['NE']}")
    if "KEEPCASE KC" in content:
        content = content.replace("KEEPCASE KC", f"KEEPCASE {LONG_TO_UTF8['KC']}")
    if "FORBIDDENWORD FB" in content:
        content = content.replace("FORBIDDENWORD FB", f"FORBIDDENWORD {LONG_TO_UTF8['FB']}")
    lines = content.split('\n')
    new_lines = []
    for line in lines:
        line_strip = line.strip()
        if not line_strip or line_strip.startswith('#'):
            new_lines.append(line)
            continue
        parts = line.split()
        if len(parts) == 2 and parts[0] == 'NOSUGGEST':
            flag = parts[1]
            if flag in LONG_TO_UTF8:
                parts[1] = LONG_TO_UTF8[flag]
            new_lines.append(" ".join(parts))
        elif len(parts) >= 4 and parts[0] in ('SFX', 'PFX') and parts[2] in ('Y', 'N'):
            flag = parts[1]
            if flag in LONG_TO_UTF8:
                parts[1] = LONG_TO_UTF8[flag]
            new_lines.append(" ".join(parts))
        elif len(parts) >= 2 and parts[0] in ('SFX', 'PFX'):
            flag = parts[1]
            if flag in LONG_TO_UTF8:
                parts[1] = LONG_TO_UTF8[flag]
            if len(parts) >= 4:
                add_field = parts[3]
                if '/' in add_field:
                    prefix_str, flags_str = add_field.split('/', 1)
                    remapped_flags = remap_flag_string(flags_str)
                    parts[3] = f"{prefix_str}/{remapped_flags}"
            new_lines.append(" ".join(parts))
        else:
            new_lines.append(line)
            
    # Separate header lines from SFX/PFX blocks in tr.aff and sort SFX/PFX blocks alphabetically
    header_lines = []
    sfx_blocks = {}  # flag -> list of lines
    curr_flag = None
    for line in new_lines:
        line_strip = line.strip()
        if len(line_strip.split()) >= 2 and line_strip.split()[0] in ('SFX', 'PFX'):
            flag = line_strip.split()[1]
            curr_flag = flag
            if curr_flag not in sfx_blocks:
                sfx_blocks[curr_flag] = []
            sfx_blocks[curr_flag].append(line)
        elif curr_flag is not None and (not line_strip or line_strip.startswith('#')):
            # trailing comments/blank lines end the block
            curr_flag = None
            header_lines.append(line)
        elif curr_flag is not None:
            sfx_blocks[curr_flag].append(line)
        else:
            header_lines.append(line)

    # Drop exactly-duplicated rules within each block. Hunspell applies the
    # first match, so a byte-identical repeat is dead weight — it only inflates
    # the file and the load-time rule table. The block header declares its rule
    # count, so it has to be rewritten to match or Hunspell misparses the block.
    _dead_aff_flags = {LONG_TO_UTF8[k] for k in ('NX', 'VL', 'Vb', 'Vf') if k in LONG_TO_UTF8}
    for _df in _dead_aff_flags:
        sfx_blocks.pop(_df, None)
    _aff_dropped = 0
    for flag, block in sfx_blocks.items():
        header, rules = block[0], block[1:]
        seen = set()
        kept = []
        for r in rules:
            key = r.strip()
            if key in seen:
                _aff_dropped += 1
                continue
            seen.add(key)
            kept.append(r)
        parts = header.split()
        if len(parts) >= 4 and parts[2] in ('Y', 'N'):
            parts[3] = str(len(kept))
            header = " ".join(parts)
        sfx_blocks[flag] = [header] + kept

    if _aff_dropped:
        print(f"Removed {_aff_dropped:,} duplicate affix rules.")

    sorted_aff_content = "\n".join(header_lines).rstrip() + "\n\n"
    for flag in sorted(sfx_blocks.keys()):
        sorted_aff_content += "\n".join(sfx_blocks[flag]) + "\n\n"

    with open(os.path.join(base_dir, 'tr.aff'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(sorted_aff_content.strip() + "\n")

    # Remap tr.dic in-place: convert numeric flags + 3-char proper-noun flags to UTF-8
    print("Remapping tr.dic to FLAG UTF-8...")
    import sys
    sys.path.insert(0, base_dir)
    from tools.migrate_dictionary import migrate_line as _migrate_line
    with open(os.path.join(base_dir, 'tr.dic'), 'r', encoding='utf-8') as f:
        dic_raw_lines = f.readlines()
    dic_count_str = dic_raw_lines[0].strip()
    dic_data = dic_raw_lines[1:]
    dic_out = []
    dic_migrated = 0
    for _i, _line in enumerate(dic_data, start=2):
        _ls = _line.rstrip()
        if not _ls or _ls.startswith('#'):
            continue
        if '/' not in _ls:
            dic_out.append(_ls + '\n')
            dic_migrated += 1
            continue
        _word, _flag_part = _ls.split('/', 1)
        _parts = _flag_part.split(',')
        _only_vowel = 'only_vowel' in _parts
        _parts = [p for p in _parts if p != 'only_vowel']
        _numeric = [p.strip() for p in _parts if not (p.strip().startswith('p') and len(p.strip()) == 3)]
        _proper  = [p.strip() for p in _parts if p.strip().startswith('p') and len(p.strip()) == 3]
        if _numeric:
            _fake = _word + '/' + ','.join(_numeric)
            _mig, _ = _migrate_line(_fake, _i, set(), only_vowel=_only_vowel)
            if _mig and '/' in _mig:
                _w2, _fc = _mig.split('/', 1)
                _utf8 = remap_flag_string(_fc)
            else:
                _w2, _utf8 = _word, ''
        else:
            _w2, _utf8 = _word, ''
        if _proper:
            _utf8 += ''.join(LONG_TO_UTF8[p] for p in _proper if p in LONG_TO_UTF8)
        dic_out.append((_w2 + '/' + _utf8 if _utf8 else _w2) + '\n')
        dic_migrated += 1

    # Drop byte-identical duplicate entries. These come from lemmas that appear
    # more than once in the source lexicon under different POS (e.g. 'rate' as
    # both Noun and Adjective) but map to the same stem class and flag chain.
    # Entries for the same word with *different* flags are kept: Hunspell treats
    # them as homonyms and each contributes its own paradigm.
    # Include numeral stems (N5..ND), superscript stems, and custom names/abbreviations skipped by English/verb filters
    for _vs in _VIRTUAL_STEMS:
        if _vs[0].isdigit() or any(c in SUPERSCRIPT_DIGITS for c in _vs.split('/')[0]):
            dic_out.append(_vs + '\n')
    for _extra_entry in (
        'Always/∍∎∥⊈⊉⊊⊋⊌⊍⊎⊏', 'BI/⊈⊉⊊⊋⊌⊍⊎⊏', 'Bi/∍∥≩⊘⊙⊚⊛⊜⊝⊞⊟',
        'EFFE/⊘⊙⊚⊛⊜⊝⊞⊟', 'Edge/∍∥≩⊘⊙⊚⊛⊜⊝⊞⊟', 'First/∍∥≩⊘⊙⊚⊛⊜⊝⊞⊟',
        'GOG/⊐⊑⊒⊓⊔⊕⊖⊗⊘⊙⊚⊛⊜⊝⊞⊟', 'LİST/⊘⊙⊚⊛⊜⊝⊞⊟', 'MES/⊘⊙⊚⊛⊜⊝⊞⊟',
        'MİLE/⊘⊙⊚⊛⊜⊝⊞⊟', 'PUR/⊐⊑⊒⊓⊔⊕⊖⊗⊘⊙⊚⊛⊜⊝⊞⊟', 'Seat/∍∎∥⊈⊉⊊⊋⊌⊍⊎⊏',
        'Side/∍∥≩⊘⊙⊚⊛⊜⊝⊞⊟', 'Total/∀∂∄∌∍∎∖∙∡∢∧∨∩∪∫∭∲∴∶∸∺∻∼∽∿≂≄≆≉≊≋≌≍≎≕≣≤≩≽',
        'WHO/⊐⊑⊒⊓⊔⊕⊖⊗', 'Ü', 'öl/⊠⊡⊢⊣⊤⊥⊦⊧',
    ):
        dic_out.append(_extra_entry + '\n')

    _seen_entries = set()
    _deduped = []
    for _e in dic_out:
        if _e in _seen_entries:
            continue
        _seen_entries.add(_e)
        _deduped.append(_e)
    _dic_dropped = len(dic_out) - len(_deduped)
    dic_out = _deduped
    dic_migrated = len(dic_out)
    if _dic_dropped:
        print(f"Removed {_dic_dropped:,} duplicate dictionary entries.")

    # Sort tr.dic entries alphabetically for easier navigation
    dic_out.sort(key=lambda s: (_tlc(s.split('/')[0]), s))

    with open(os.path.join(base_dir, 'tr.dic'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(str(dic_migrated) + '\n')
        f.writelines(dic_out)
    print(f"tr.dic remapped: {dic_migrated} entries.")

    print("Compile complete!")

    # Validate the pair we just wrote. A build that produced a broken or
    # incomplete dictionary must not report success.
    print("\nValidating output...")
    from validate_build import validate
    errors, warnings = validate(os.path.join(base_dir, 'tr.dic'), os.path.join(base_dir, 'tr.aff'), run_tests=False)
    for w in warnings:
        print(f"  WARNING: {w}")
    for e in errors:
        print(f"  ERROR:   {e}")
    if errors:
        raise SystemExit(
            f"\nBuild produced an invalid dictionary: {len(errors)} error(s). "
            f"tr.dic/tr.aff should not be shipped."
        )
    print(f"Validation passed ({len(warnings)} warning(s)).")

if __name__ == "__main__":
    compile_dictionary()
