"use strict";
/* Interface texts: key -> [ru, kk, en]. index.html uses data-i18n / data-i18n-ph, app.js uses t(key, params). */
const LANGS = ["ru", "kk", "en"];
// kk uses ru-RU number format: some browsers have no kk-KZ data and print 30,000 instead of 30 000
const LOCALES = { ru: "ru-RU", kk: "ru-RU", en: "en-US" };
const TEXTS = {
  page_title: ["PaterTap — жильё и соседи для студентов", "PaterTap — студенттерге баспана және бөлмелестер", "PaterTap — student housing and roommates"],
  subtitle: ["жильё и соседи для студентов", "студенттерге баспана және бөлмелестер", "student housing and roommates"],
  language: ["Язык сайта", "Сайт тілі", "Site language"],
  footer: ["PaterTap v1.1 · AWS Lambda + DynamoDB + Gemini · объявления демонстрационные", "PaterTap v1.1 · AWS Lambda + DynamoDB + Gemini · хабарландырулар демонстрациялық", "PaterTap v1.1 · AWS Lambda + DynamoDB + Gemini · demo listings"],

  tab_catalog: ["Каталог", "Каталог", "Catalog"],
  tab_ai: ["ИИ-помощник", "ЖИ-көмекші", "AI assistant"],
  tab_roommates: ["Соседи", "Бөлмелестер", "Roommates"],
  tab_add: ["Разместить", "Жариялау", "Post a listing"],
  tab_stats: ["Статистика", "Статистика", "Statistics"],

  login: ["Войти / Регистрация", "Кіру / Тіркелу", "Sign in / Sign up"],
  logout: ["Выйти", "Шығу", "Sign out"],
  account: ["аккаунт", "аккаунт", "account"],
  logged_in: ["Вы вошли в аккаунт", "Аккаунтқа кірдіңіз", "You are signed in"],
  login_cancelled: ["Вход не завершён, попробуйте ещё раз.", "Кіру аяқталмады, қайталап көріңіз.", "Sign-in was not finished, try again."],
  login_failed: ["Не удалось войти, попробуйте ещё раз.", "Кіру мүмкін болмады, қайталап көріңіз.", "Could not sign in, try again."],
  need_login_inquiry: ["Войдите, чтобы отправить заявку", "Өтінім жіберу үшін аккаунтқа кіріңіз", "Sign in to contact the owner"],
  need_login_ai: ["Войдите, чтобы спросить ИИ-помощника", "ЖИ-көмекшіге сұрақ қою үшін аккаунтқа кіріңіз", "Sign in to ask the AI assistant"],
  need_login_profile: ["Войдите, чтобы сохранить анкету", "Сауалнаманы сақтау үшін аккаунтқа кіріңіз", "Sign in to save your profile"],
  need_login_listing: ["Войдите, чтобы опубликовать объявление", "Хабарландыру жариялау үшін аккаунтқа кіріңіз", "Sign in to post a listing"],
  need_login: ["Войдите в аккаунт, чтобы выполнить это действие.", "Бұл әрекет үшін аккаунтқа кіріңіз.", "Sign in to do this."],
  error_status: ["Ошибка {status}", "Қате {status}", "Error {status}"],
  api_down: ["API недоступно: {error}", "API қолжетімсіз: {error}", "The API is unavailable: {error}"],

  loading: ["Загрузка…", "Жүктелуде…", "Loading…"],
  any: ["Любой", "Кез келген", "Any"],
  from: ["от", "бастап", "from"],
  to: ["до", "дейін", "to"],
  close: ["Закрыть", "Жабу", "Close"],

  filters: ["Фильтры", "Сүзгілер", "Filters"],
  reset: ["Сбросить", "Тазарту", "Reset"],
  search: ["Поиск", "Іздеу", "Search"],
  search_ph: ["балкон, метро, IITU…", "балкон, метро, IITU…", "balcony, metro, IITU…"],
  city: ["Город", "Қала", "City"],
  all_cities: ["Все города", "Барлық қалалар", "All cities"],
  district: ["Район", "Аудан", "District"],
  choose_city: ["Выберите город", "Қаланы таңдаңыз", "Choose a city"],
  price_month: ["Цена, ₸/мес", "Бағасы, ₸/ай", "Price, ₸/month"],
  housing_type: ["Тип жилья", "Баспана түрі", "Housing type"],
  type_room: ["Комната", "Бөлме", "Room"],
  type_apartment: ["Квартира", "Пәтер", "Apartment"],
  type_studio: ["Студия", "Студия", "Studio"],
  type_bed: ["Койко-место", "Төсек-орын", "Bed"],
  rooms: ["Комнат", "Бөлме саны", "Rooms"],
  area_from: ["Площадь от, м²", "Ауданы кемінде, м²", "Area from, m²"],
  university_near: ["Университет рядом", "Жақын университет", "Nearby university"],
  walk_label: ["Пешком до университета:", "Университетке жаяу:", "Walk to university:"],
  walk_any: ["любое", "кез келген", "any"],
  walk_up_to: ["до {n} мин", "{n} минутқа дейін", "up to {n} min"],
  move_in_by: ["Заезд не позже", "Көшіп кіру мерзімі (кешіктірмей)", "Move in no later than"],
  amenities: ["Удобства", "Жағдайлары", "Amenities"],
  furnished: ["С мебелью", "Жиһазы бар", "Furnished"],
  pets_ok: ["Можно с животными", "Жануармен тұруға болады", "Pets allowed"],
  internet: ["Интернет", "Интернет", "Internet"],
  utilities: ["Коммуналка включена", "Коммуналдық төлем бағаға кіреді", "Utilities included"],
  sort: ["Сортировка", "Сұрыптау", "Sort by"],
  sort_price_asc: ["Сначала дешевле", "Алдымен арзаны", "Cheapest first"],
  sort_price_desc: ["Сначала дороже", "Алдымен қымбаты", "Most expensive first"],
  sort_new: ["Сначала новые", "Алдымен жаңасы", "Newest first"],
  sort_area: ["Больше площадь", "Ауданы үлкені", "Largest first"],
  sort_walk: ["Ближе к университету", "Университетке жақыны", "Closest to university"],
  more: ["Показать ещё", "Тағы көрсету", "Show more"],
  found: ["Найдено: {n}", "Табылды: {n}", "Found: {n}"],
  found_range: ["Найдено: {n} · от {min} до {max}", "Табылды: {n} · {min} – {max}", "Found: {n} · {min} to {max}"],
  nothing: ["Ничего не найдено. Попробуйте ослабить фильтры или спросите ИИ-помощника.", "Ештеңе табылмады. Сүзгілерді жеңілдетіп көріңіз немесе ЖИ-көмекшіден сұраңыз.", "Nothing found. Loosen the filters or ask the AI assistant."],

  chip_q: ["поиск", "іздеу", "search"],
  chip_city: ["город", "қала", "city"],
  chip_district: ["район", "аудан", "district"],
  chip_min_price: ["от", "бағасы кемінде", "from"],
  chip_max_price: ["до", "бағасы ең көбі", "up to"],
  chip_type: ["тип", "түрі", "type"],
  chip_rooms_min: ["комнат от", "бөлме кемінде", "rooms from"],
  chip_rooms_max: ["комнат до", "бөлме ең көбі", "rooms up to"],
  chip_area_min: ["площадь от", "ауданы кемінде", "area from"],
  chip_university: ["рядом с", "университет", "near"],
  chip_max_walk: ["пешком до, мин", "жаяу ең көбі, мин", "walk up to, min"],
  chip_available_by: ["заезд до", "көшіп кіру", "move in by"],
  chip_furnished: ["мебель", "жиһаз", "furnished"],
  chip_pets: ["животные", "жануарлар", "pets"],
  chip_internet: ["интернет", "интернет", "internet"],
  chip_utilities_included: ["коммуналка вкл.", "коммуналдық төлем ішінде", "utilities incl."],

  per_month: ["/мес", "/ай", "/month"],
  rooms_area: ["{rooms} комн · {area} м²", "{rooms} бөлме · {area} м²", "{rooms} rm · {area} m²"],
  walk_to: ["{n} мин до {u}", "{u}: жаяу {n} мин", "{n} min to {u}"],
  walk_to_long: ["{n} мин пешком до {u}", "{u}: жаяу {n} минут", "{n} min walk to {u}"],
  free_from: ["с {date}", "{date} бастап", "from {date}"],
  free_from_long: ["свободно с {date}", "{date} бастап бос", "available from {date}"],
  listing_warning: ["ID {id}. Перед оплатой проверьте собственника и договор.", "ID {id}. Төлем жасамас бұрын меншік иесі мен келісімшартты тексеріңіз.", "ID {id}. Check the owner and the contract before paying."],

  contact_owner: ["Связаться с владельцем", "Иесімен байланысу", "Contact the owner"],
  your_name: ["Ваше имя", "Атыңыз", "Your name"],
  phone_or_tg: ["Телефон или Telegram", "Телефон немесе Telegram", "Phone or Telegram"],
  message: ["Сообщение", "Хабарлама", "Message"],
  send: ["Отправить", "Жіберу", "Send"],
  inquiry_sent: ["Заявка отправлена владельцу", "Өтінім иесіне жіберілді", "Your request was sent to the owner"],

  ai_title: ["ИИ-помощник по жилью", "Баспана бойынша ЖИ-көмекші", "AI housing assistant"],
  ai_intro: ["Опишите, что ищете, своими словами. Помощник подберёт варианты только из каталога PaterTap. Демо-данные: перед оплатой всегда проверяйте собственника и договор.", "Не іздеп жүргеніңізді өз сөзіңізбен жазыңыз. Көмекші нұсқаларды тек PaterTap каталогынан таңдайды. Демо-деректер: төлем жасамас бұрын меншік иесі мен келісімшартты міндетті түрде тексеріңіз.", "Describe what you are looking for in your own words. The assistant only suggests options from the PaterTap catalog. Demo data: always check the owner and the contract before paying."],
  ai_ph: ["Например: ищу комнату до 70 000 в Алматы, рядом с IITU, можно с котом", "Мысалы: Алматыдан 70 000 теңгеге дейін, IITU жанынан, мысықпен тұруға болатын бөлме іздеймін", "For example: a room under 70,000 in Almaty near IITU, cat allowed"],
  ai_ex1: ["Студия до 150 000 с мебелью в Бостандыкском районе", "Бостандық ауданынан 150 000 теңгеге дейін жиһазы бар студия", "Furnished studio under 150,000 in Bostandyk"],
  ai_ex2: ["Квартира на двоих в Астане рядом с ENU", "Астанада ENU жанынан екі адамға пәтер", "Apartment for two in Astana near ENU"],
  ai_ex3: ["Самая дешёвая комната с интернетом рядом с KBTU", "KBTU жанындағы интернеті бар ең арзан бөлме", "Cheapest room with internet near KBTU"],
  ask: ["Спросить", "Сұрау", "Ask"],
  thinking: ["Думаю…", "Ойланып жатырмын…", "Thinking…"],
  ai_meta: ["Модель {model} · {s} с", "Модель {model} · {s} с", "Model {model} · {s} s"],
  ai_apply: ["Открыть эти фильтры в каталоге", "Осы сүзгілерді каталогта ашу", "Open these filters in the catalog"],

  match_title: ["Подбор соседа", "Бөлмелес таңдау", "Find a roommate"],
  roommate_gender: ["Пол соседа", "Бөлмелестің жынысы", "Roommate's gender"],
  gender: ["Пол", "Жынысы", "Gender"],
  choose: ["Выберите", "Таңдаңыз", "Choose"],
  gender_male: ["Мужской", "Ер", "Male"],
  gender_female: ["Женский", "Әйел", "Female"],
  my_languages: ["Я говорю на", "Мен сөйлейтін тілдер", "I speak"],
  languages: ["Языки", "Тілдер", "Languages"],
  lang_kk: ["Казахский", "Қазақша", "Kazakh"],
  lang_ru: ["Русский", "Орысша", "Russian"],
  lang_en: ["Английский", "Ағылшынша", "English"],
  budget_month: ["Бюджет, ₸/мес", "Бюджет, ₸/ай", "Budget, ₸/month"],
  sleep: ["Режим сна", "Ұйқы режимі", "Sleep schedule"],
  sleep_early: ["Жаворонок", "Ерте тұрады", "Early bird"],
  sleep_late: ["Сова", "Кеш жатады", "Night owl"],
  cleanliness: ["Чистоплотность", "Тазалық", "Tidiness"],
  clean_tidy: ["Аккуратный", "Ұқыпты", "Tidy"],
  clean_moderate: ["Средне", "Орташа", "Average"],
  clean_messy: ["Творческий беспорядок", "Шығармашылық ретсіздік", "Creative mess"],
  sociability: ["Общительность", "Көпшілдік", "Sociability"],
  social_quiet: ["Тихий", "Тыныш", "Quiet"],
  social_moderate: ["Средне", "Орташа", "Average"],
  social_social: ["Общительный", "Көпшіл", "Outgoing"],
  i_smoke: ["Курю", "Темекі шегемін", "I smoke"],
  i_have_pet: ["Есть питомец", "Үй жануарым бар", "I have a pet"],
  find_match: ["Найти совместимых", "Сәйкес келетіндерді табу", "Find matches"],
  add_profile: ["Добавить свою анкету", "Өз сауалнамаңызды қосу", "Add your profile"],
  name: ["Имя", "Аты", "Name"],
  about: ["О себе", "Өзіңіз туралы", "About you"],
  save_profile: ["Сохранить анкету", "Сауалнаманы сақтау", "Save profile"],
  profile_saved: ["Анкета сохранена", "Сауалнама сақталды", "Profile saved"],
  no_profiles: ["Подходящих анкет пока нет.", "Сәйкес сауалнамалар әзірге жоқ.", "No matching profiles yet."],
  budget_of: ["бюджет {sum}", "бюджеті {sum}", "budget {sum}"],
  traits_clean: ["чистота: {v}", "тазалық: {v}", "tidiness: {v}"],
  traits_social: ["общительность: {v}", "көпшілдік: {v}", "sociability: {v}"],
  smokes: ["курит", "темекі шегеді", "smokes"],
  has_pet: ["с питомцем", "үй жануары бар", "has a pet"],

  add_title: ["Разместить объявление", "Хабарландыру жариялау", "Post a listing"],
  title: ["Название", "Атауы", "Title"],
  type: ["Тип", "Түрі", "Type"],
  area: ["Площадь, м²", "Ауданы, м²", "Area, m²"],
  nearest_university: ["Ближайший университет", "Ең жақын университет", "Nearest university"],
  walk_minutes: ["Минут пешком до него", "Оған жаяу, минут", "Minutes on foot"],
  available_from: ["Свободно с", "Қашаннан бос", "Available from"],
  description: ["Описание", "Сипаттама", "Description"],
  publish: ["Опубликовать", "Жариялау", "Publish"],
  published: ["Опубликовано: {id}", "Жарияланды: {id}", "Published: {id}"],

  stats_title: ["Статистика каталога", "Каталог статистикасы", "Catalog statistics"],
  st_listings: ["Объявлений", "Хабарландырулар", "Listings"],
  st_avg: ["Средняя цена", "Орташа баға", "Average price"],
  st_range: ["Диапазон", "Баға аралығы", "Price range"],
  st_roommates: ["Анкет соседей", "Бөлмелес сауалнамалары", "Roommate profiles"],
  st_inquiries: ["Заявок владельцам", "Иелеріне өтінімдер", "Requests to owners"],
  st_by_district: ["Средняя цена по районам", "Аудандар бойынша орташа баға", "Average price by district"],
  st_by_type: ["По типу жилья", "Баспана түрі бойынша", "By housing type"],
};

let LANG = "ru";
try { if (LANGS.includes(localStorage.getItem("lang"))) LANG = localStorage.getItem("lang"); } catch { /* storage blocked */ }

function t(key, params = {}) {
  const row = TEXTS[key];
  if (!row) return key;
  return row[LANGS.indexOf(LANG)].replace(/\{(\w+)\}/g, (_, name) => params[name] ?? "");
}

function applyStaticTexts() {
  document.documentElement.lang = LANG;
  document.title = t("page_title");
  document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  document.querySelectorAll("[data-i18n-ph]").forEach((el) => { el.placeholder = t(el.dataset.i18nPh); });
  document.querySelectorAll("[data-i18n-label]").forEach((el) => { el.setAttribute("aria-label", t(el.dataset.i18nLabel)); });
  document.querySelectorAll("[data-lang]").forEach((b) => {
    b.classList.toggle("active", b.dataset.lang === LANG);
    b.setAttribute("aria-pressed", String(b.dataset.lang === LANG));
  });
}

function setLang(lang) {
  if (!LANGS.includes(lang) || lang === LANG) return;
  LANG = lang;
  try { localStorage.setItem("lang", lang); } catch { /* storage blocked */ }
  applyStaticTexts();
  document.dispatchEvent(new Event("langchange"));
}

document.querySelectorAll("[data-lang]").forEach((b) => b.addEventListener("click", () => setLang(b.dataset.lang)));
applyStaticTexts();
