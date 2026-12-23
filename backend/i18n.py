"""Texts the API returns to people, in Russian, Kazakh and English.

The site sends the chosen language in the Accept-Language header. Unknown or missing = Russian.
"""
LANGS = ("ru", "kk", "en")
DEFAULT_LANG = "ru"

MESSAGES = {
    # request
    "body_too_big": ("Слишком большой запрос.", "Сұраныс тым үлкен.", "The request is too large."),
    "body_not_json": ("Тело запроса должно быть JSON.", "Сұраныс денесі JSON болуы керек.", "The request body must be JSON."),
    "body_not_object": ("Тело запроса должно быть JSON-объектом.", "Сұраныс денесі JSON-объект болуы керек.", "The request body must be a JSON object."),
    "not_found": ("Не найдено.", "Табылмады.", "Not found."),
    "method_not_allowed": ("Метод не поддерживается.", "Бұл әдіске қолдау көрсетілмейді.", "Method not allowed."),
    "internal": ("Внутренняя ошибка сервера.", "Сервердің ішкі қатесі.", "Internal server error."),
    "login_required": ("Войдите в аккаунт, чтобы выполнить это действие.", "Бұл әрекет үшін аккаунтқа кіріңіз.", "Sign in to do this."),
    # validation
    "required": ("Заполните поле «{field}».", "«{field}» өрісін толтырыңыз.", "Fill in the “{field}” field."),
    "length": ("Поле «{field}»: от {lo} до {hi} символов.", "«{field}» өрісі: {lo}–{hi} таңба.", "“{field}”: {lo} to {hi} characters."),
    "not_integer": ("Поле «{field}» должно быть целым числом.", "«{field}» өрісі бүтін сан болуы керек.", "“{field}” must be a whole number."),
    "out_of_range": ("Поле «{field}»: от {lo} до {hi}.", "«{field}» өрісі: {lo}–{hi} аралығында.", "“{field}”: {lo} to {hi}."),
    "price_order": ("Минимальная цена больше максимальной.", "Ең төменгі баға ең жоғарғысынан үлкен.", "The minimum price is above the maximum."),
    "bad_type": ("Неизвестный тип жилья: {value}.", "Белгісіз баспана түрі: {value}.", "Unknown housing type: {value}."),
    "bad_date": ("Дата должна быть в формате ГГГГ-ММ-ДД.", "Күн ЖЖЖЖ-АА-КК пішімінде болуы керек.", "The date must look like YYYY-MM-DD."),
    "bad_sort": ("Сортировка: одно из {values}.", "Сұрыптау: мыналардың бірі: {values}.", "Sort must be one of {values}."),
    "bad_profile": ("Проверьте режим сна, чистоплотность и общительность.", "Ұйқы режимін, тазалық пен көпшілдікті тексеріңіз.", "Check sleep schedule, tidiness and sociability."),
    "bad_gender": ("Выберите пол: мужской или женский.", "Жынысты таңдаңыз: ер немесе әйел.", "Choose a gender: male or female."),
    "bad_languages": ("Выберите хотя бы один язык: казахский, русский или английский.", "Кемінде бір тілді таңдаңыз: қазақша, орысша немесе ағылшынша.", "Choose at least one language: Kazakh, Russian or English."),
    "listing_not_found": ("Объявление не найдено.", "Хабарландыру табылмады.", "Listing not found."),
    "too_many_posts": ("Слишком много публикаций, попробуйте через час.", "Жарияланым тым көп, бір сағаттан кейін қайталап көріңіз.", "Too many posts, try again in an hour."),
    "too_many_inquiries": ("Слишком много заявок, попробуйте через час.", "Өтінім тым көп, бір сағаттан кейін қайталап көріңіз.", "Too many requests to owners, try again in an hour."),
    # AI
    "ai_not_configured": ("ИИ не настроен: ключ Gemini не задан в SSM Parameter Store.", "ЖИ бапталмаған: Gemini кілті SSM Parameter Store-да берілмеген.", "The AI is not set up: no Gemini key in SSM Parameter Store."),
    "ai_user_limit": ("Лимит вопросов к ИИ исчерпан, попробуйте через час.", "ЖИ-ге қойылатын сұрақ лимиті бітті, бір сағаттан кейін қайталап көріңіз.", "You have reached the AI question limit, try again in an hour."),
    "ai_daily_limit": ("Дневной лимит ИИ для сервиса исчерпан, попробуйте завтра.", "Сервистің ЖИ бойынша күндік лимиті бітті, ертең қайталап көріңіз.", "The service has reached its daily AI limit, try again tomorrow."),
    "ai_quota": ("Квота Gemini исчерпана, попробуйте через минуту.", "Gemini квотасы бітті, бір минуттан кейін қайталап көріңіз.", "The Gemini quota is used up, try again in a minute."),
    "ai_upstream": ("Ошибка Gemini ({status}).", "Gemini қатесі ({status}).", "Gemini error ({status})."),
    "ai_timeout": ("ИИ не ответил вовремя, попробуйте ещё раз.", "ЖИ уақытында жауап бермеді, қайталап көріңіз.", "The AI did not answer in time, try again."),
    "ai_bad_output": ("ИИ вернул некорректный ответ, переформулируйте вопрос.", "ЖИ қате жауап қайтарды, сұрақты басқаша қойып көріңіз.", "The AI returned a broken answer, try rephrasing."),
    "ai_reminder": ("Перед оплатой проверьте собственника и договор.", "Төлем жасамас бұрын меншік иесі мен келісімшартты тексеріңіз.", "Check the owner and the contract before paying."),
    # roommate matching: why the score is what it is
    "r_budget_same": ("бюджет совпадает", "бюджет сәйкес келеді", "budget matches"),
    "r_budget_diff": ("бюджет отличается на {percent}%", "бюджет айырмасы {percent}%", "budget differs by {percent}%"),
    "r_sleep": ("разный режим сна", "ұйқы режимі әртүрлі", "different sleep schedule"),
    "r_clean": ("разные привычки к чистоте", "тазалыққа көзқарасы әртүрлі", "different tidiness habits"),
    "r_social": ("разная общительность", "көпшілдігі әртүрлі", "different sociability"),
    "r_smoking": ("отношение к курению", "темекіге көзқарасы әртүрлі", "different views on smoking"),
    "r_pets": ("отношение к животным", "жануарларға көзқарасы әртүрлі", "different views on pets"),
    "r_city": ("другой город", "басқа қала", "another city"),
    "r_language_same": ("есть общий язык", "ортақ тіл бар", "shares a language"),
    "r_language_none": ("нет общего языка", "ортақ тіл жоқ", "no shared language"),
}

FIELDS = {
    "title": ("название", "атауы", "title"),
    "city": ("город", "қала", "city"),
    "district": ("район", "аудан", "district"),
    "type": ("тип жилья", "баспана түрі", "housing type"),
    "price": ("цена", "баға", "price"),
    "min_price": ("цена от", "баға, бастап", "price from"),
    "max_price": ("цена до", "баға, дейін", "price to"),
    "rooms": ("количество комнат", "бөлме саны", "rooms"),
    "rooms_min": ("комнат от", "бөлме саны, бастап", "rooms from"),
    "rooms_max": ("комнат до", "бөлме саны, дейін", "rooms to"),
    "area_m2": ("площадь", "ауданы, м²", "area"),
    "area_min": ("площадь от", "ауданы, бастап", "area from"),
    "walk_min": ("минут пешком", "жаяу, минут", "walking minutes"),
    "max_walk": ("минут пешком", "жаяу, минут", "walking minutes"),
    "university": ("университет", "университет", "university"),
    "description": ("описание", "сипаттама", "description"),
    "available_from": ("свободно с", "қашаннан бос", "available from"),
    "name": ("имя", "аты", "name"),
    "budget": ("бюджет", "бюджет", "budget"),
    "bio": ("о себе", "өзі туралы", "about me"),
    "contact": ("контакт", "байланыс", "contact"),
    "message": ("сообщение", "хабарлама", "message"),
    "prompt": ("вопрос", "сұрақ", "question"),
}


def pick_lang(accept_language):
    """'kk-KZ,ru;q=0.9' -> 'kk'. The first language wins; anything unsupported -> Russian."""
    first = (accept_language or "").split(",")[0].split(";")[0].strip().lower()[:2]
    return first if first in LANGS else DEFAULT_LANG


def text_lang(text):
    """Language of a written answer: Kazakh-only letters -> kk, other Cyrillic -> ru, otherwise en."""
    low = text.lower()
    if any(c in "әғқңөұүһі" for c in low):
        return "kk"
    return "ru" if any("а" <= c <= "я" for c in low) else "en"


def with_reminder(answer):
    """Add the payment reminder in the language of the answer (the model sometimes mixed languages)."""
    for reminder in MESSAGES["ai_reminder"]:
        answer = answer.replace(reminder, "")
    answer = answer.strip()
    return f"{answer} {translate(text_lang(answer), 'ai_reminder')}".strip()


def translate(lang, code, **params):
    index = LANGS.index(lang)
    if "field" in params:
        names = FIELDS.get(params["field"])
        params["field"] = names[index] if names else params["field"]
    return MESSAGES[code][index].format(**params)


def localize(row, lang):
    """Demo rows carry title_kk, title_en, ... Return the row with texts in one language."""
    out = {}
    for key, value in row.items():
        if key.endswith(("_kk", "_en")):
            continue
        out[key] = row.get(f"{key}_{lang}") or value
    return out
