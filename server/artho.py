"""Άρθρο πριν από όνομα ομάδας στα κείμενα του AI: «η Έβερτον», «της Μπέρνλι» (όχι «ο Έβερτον», «του Μπέρνλι», «το Στόουκ»).
Δεν αγγίζει: ονόματα που είναι αρσενικά στα ελληνικά (Ολυμπιακός, Άρης, ΠΑΟΚ…) και πληθυντικό (οι Ρέιντζερς)."""
import re
MASC = re.compile(r"(ός|ος|ής|ης|άς|ας|ων|ών)$")
CAPS = {'ΠΑΟΚ', 'ΟΦΗ', 'ΠΑΣ', 'ΑΠΟΕΛ', 'ΑΟΚ', 'ΟΦΙ'}
SKIP = {'Τάουν', 'Σίτι', 'Γιουνάιτεντ', 'Γιουν', 'Κλαμπ', 'Ρόβερς', 'Κάουντι', 'Αθλέτικ', 'Παρκ', 'Σάουθ', 'Ιστ', 'Γουέστ', 'Ρεάλ', 'Σεντ', 'Γιουνιβέρσιτι'}
PLUR = re.compile(r"(ερς|ανς|αντς)$")
ACC = {'για', 'από', 'με', 'κατά', 'προς', 'σε', 'χωρίς', 'εναντίον', 'απέναντι', 'νίκησε', 'κέρδισε', 'νικήσει', 'κερδίσει', 'έχει', 'ευνοεί', 'θέλει', 'δείχνουν', 'δείχνει', 'και για'}
def _n(w): return 'ν' if re.match(r"(?:[αάεέηήιίοόυύωώκπτξψ]|μπ|ντ|γκ|[a-zA-Z])", w.lower()) else ''
def names(h, a):
    out = set()
    for t in (h, a):
        t = str(t or '').strip(); w = t.split()
        if not w or any(MASC.search(x) or x in CAPS for x in w): continue
        out.add(t)
        for x in {w[0], ' '.join(w[:2])} | ({w[-1]} if w[-1] not in SKIP else set()):   # και σκέτο «Τότον», «Όριεντ»
            if len(x) > 3 and x not in SKIP and not PLUR.search(x): out.add(x)
    return sorted(out, key=len, reverse=True)
def fix(why, h, a):
    N = names(h, a)
    if not why or not N: return why
    rx = re.compile(r"(?<![\w])(?:(\w+)( ))?([Οο]|[Ττ]ο|[Ττ]ον|[Ττ]ου|[Σσ]το|[Σσ]τον) (" + '|'.join(map(re.escape, N)) + r")(?!\w)")
    def one(m):
        pre, sp, art, nm = m[1] or '', m[2] or '', m[3], m[4]; l = art.lower()
        if l == 'ο': r = 'η'
        elif l == 'του': r = 'της'
        elif l == 'τον': r = 'τη' + _n(nm)
        elif l in ('στο', 'στον'): r = 'στη' + _n(nm)
        else: r = 'τη' + _n(nm) if pre.lower() in ACC else 'η'
        return pre + sp + (r[0].upper() + r[1:] if art[0].isupper() else r) + ' ' + nm
    out = rx.sub(one, why).replace('αήτητ', 'αήττητ')
    if all(names(t, '') for t in (h, a)):   # καμία αρσενική ομάδα: συμφωνεί και ό,τι την περιγράφει
        for x, y in ((r"\bείναι αήττητο[ςν]?(?!\w)", 'είναι αήττητη'), (r"\b(παραμείνει|μείνει|έμεινε|μένει) (?:άσκορος|άσκορο|άσκορη)(?!\w)", r"\1 χωρίς γκολ"), (r"\b(άμυνά|επίθεσή) του(?!\w)", r"\1 της")): out = re.sub(x, y, out)
    return out
