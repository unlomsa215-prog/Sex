import vk_api
from vk_api.bot_longpoll import VkBotLongPoll, VkBotEventType
from vk_api.keyboard import VkKeyboard, VkKeyboardColor
import random
import json
import time
import os
import threading
from datetime import datetime, timedelta, timezone
from functools import wraps

# ==================== НАСТРОЙКИ ====================
TOKEN = 'vk1.a.2oE7RVUEpn0Zoz9EYJBAMdTrEFO0SfJDhARleO8eVamG2NgMVEOV9pTIHNGkiQH7jxpCNIGd-'  # ⚠️ ЗАМЕНИТЕ НА НОВЫЙ ТОКЕН!
GROUP_ID = 228444618
ADMIN_PASSWORD = '1833'
REQUIRED_CHANNEL = '@ooocompfss'
REQUIRED_CHANNEL_ID = 'ooocompfss'
OWNER_LINK = 'https://vk.com/lollywhatme'
GROUP_LINK = 'https://vk.com/lossbotix_news'
BOT_DOMAIN = 'lossbotix_news'

# ПРОВЕРКА НАЛИЧИЯ ТОКЕНА
if TOKEN == 'vk1.a.2oE7RVUEpn0Zoz9EYJBAMdTrEFO0SfJDhARleO8eVamG2NgMVEOV9pTIHNGkiQH7jxpCNIGd-':
    print("⚠️ ВНИМАНИЕ! Используется тестовый токен. Замените его на свой!")

try:
    vk_session = vk_api.VkApi(token=TOKEN)
    vk = vk_session.get_api()
    longpoll = VkBotLongPoll(vk_session, GROUP_ID)
    print("✅ Подключение к VK успешно!")
except Exception as e:
    print(f"❌ Ошибка подключения к VK: {e}")
    print("Проверьте TOKEN и GROUP_ID")
    exit(1)

MOSCOW_TZ = timezone(timedelta(hours=3))

def now_moscow():
    return datetime.now(MOSCOW_TZ)

# ==================== ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ====================
def parse_amount(s: str) -> int:
    if s is None:
        raise ValueError("Пустая строка")
    s = str(s).strip().lower()
    if s == 'все':
        return None
    s = s.replace(' ', '')
    if not s:
        raise ValueError("Пустая строка")
    
    multiplier = 1
    if s.endswith('к'):
        multiplier = 1000
        s = s[:-1]
    elif s.endswith('м'):
        multiplier = 1000000
        s = s[:-1]
    elif s.endswith('в'):
        multiplier = 1000000000
        s = s[:-1]
    
    if not s:
        raise ValueError("Нет числовой части")
    
    try:
        if '.' in s:
            value = float(s) * multiplier
            return int(value)
        else:
            return int(s) * multiplier
    except ValueError:
        raise ValueError("Неверный формат числа")

def format_number(num):
    return f"{num:,}".replace(",", " ")

def send_msg(peer_id, text, keyboard=None, attachment=None):
    try:
        vk.messages.send(
            peer_id=peer_id,
            message=text,
            random_id=random.randint(1, 2**31),
            keyboard=keyboard.get_keyboard() if keyboard else None,
            attachment=attachment
        )
    except Exception as e:
        print(f"Ошибка отправки: {e}")

def get_user_display(user_id):
    try:
        user = vk.users.get(user_ids=user_id)[0]
        name = f"{user['first_name']} {user['last_name']}"
        return name
    except:
        return f"id{user_id}"

# ==================== ПРОВЕРКА ПОДПИСКИ ====================
def is_subscribed(user_id):
    try:
        response = vk.groups.isMember(group_id=REQUIRED_CHANNEL_ID, user_id=user_id)
        return response
    except Exception as e:
        print(f"Ошибка проверки подписки для {user_id}: {e}")
        return True

def require_subscription(func):
    @wraps(func)
    def wrapper(event, *args, **kwargs):
        user_id = event.obj.message['from_id']
        user = get_user(user_id)
        if user.get('admin', False):
            return func(event, *args, **kwargs)
        
        if not is_subscribed(user_id):
            keyboard = VkKeyboard(one_time=False)
            keyboard.add_button('✅ Проверить подписку', color=VkKeyboardColor.POSITIVE)
            keyboard.add_link('🔗 Подписаться', f"https://vk.com/{REQUIRED_CHANNEL_ID}")
            send_msg(event.obj.message['peer_id'], 
                     f"❌ Для использования бота подпишитесь на канал {REQUIRED_CHANNEL}\n\n"
                     f"После подписки нажмите 'Проверить подписку'", 
                     keyboard=keyboard)
            return
        return func(event, *args, **kwargs)
    return wrapper

def not_banned(func):
    @wraps(func)
    def wrapper(event, *args, **kwargs):
        user_id = event.obj.message['from_id']
        if get_user(user_id).get('banned', False):
            send_msg(event.obj.message['peer_id'], "❌ Вы забанены")
            return
        return func(event, *args, **kwargs)
    return wrapper

def not_muted(func):
    @wraps(func)
    def wrapper(event, *args, **kwargs):
        user_id = event.obj.message['from_id']
        if get_user(user_id).get('muted', False):
            send_msg(event.obj.message['peer_id'], "🔇 Вы замьючены")
            return
        return func(event, *args, **kwargs)
    return wrapper

def get_vip_multiplier(user):
    if user['vip'] == "Silver": return 1.05
    if user['vip'] == "Gold": return 1.1
    if user['vip'] == "Premium": return 1.15
    return 1.0

def get_vip_crash_boost(user):
    if user['vip'] == "Premium": return 0.85
    elif user['vip'] == "Gold": return 0.9
    elif user['vip'] == "Silver": return 0.95
    return 1.0

def get_vip_game_boost(user):
    if user['vip'] == "Premium": return 1.15
    elif user['vip'] == "Gold": return 1.10
    elif user['vip'] == "Silver": return 1.05
    return 1.0

def add_game_played(user_id):
    user = get_user(user_id)
    user['games_played'] += 1
    save_db()
    update_event_progress(user_id, "games", 1)

def can_get_daily_bonus(user_id):
    user = get_user(user_id)
    if not user['daily_bonus_time']:
        return True
    try:
        last_bonus = datetime.fromisoformat(user['daily_bonus_time'])
        return now_moscow() - last_bonus >= timedelta(hours=24)
    except:
        user['daily_bonus_time'] = None
        save_db()
        return True

def can_get_bonus(user_id):
    user = get_user(user_id)
    if not user['bonus_time']:
        return True
    try:
        last_bonus = datetime.fromisoformat(user['bonus_time'])
        return now_moscow() - last_bonus >= timedelta(hours=1)
    except:
        user['bonus_time'] = None
        save_db()
        return True

def check_vip_expired(user_id):
    user = get_user(user_id)
    if user['vip'] != "Нет" and user['vip_until']:
        try:
            if now_moscow() > datetime.fromisoformat(user['vip_until']):
                user['vip'] = "Нет"
                user['vip_until'] = None
                save_db()
        except:
            user['vip'] = "Нет"
            user['vip_until'] = None
            save_db()

# ==================== ИНИЦИАЛИЗАЦИЯ ФАЙЛОВ ====================
def init_files():
    files = ['db_vk.json', 'promocodes_vk.json', 'admin_log_vk.json', 'event_vk.json', 'checks_vk.json']
    default_data = {
        'db_vk.json': {},
        'promocodes_vk.json': {},
        'admin_log_vk.json': [],
        'event_vk.json': {"active": False, "tasks": {}, "user_progress": {}},
        'checks_vk.json': {}
    }
    for f in files:
        if not os.path.exists(f):
            with open(f, 'w', encoding='utf-8') as fp:
                json.dump(default_data[f], fp, indent=4, ensure_ascii=False)
            print(f"✅ Создан файл: {f}")

init_files()

# ==================== БАЗА ДАННЫХ ====================
def load_db():
    global users
    try:
        with open('db_vk.json', 'r', encoding='utf-8') as f:
            users = json.load(f)
        print(f"✅ Загружено {len(users)} пользователей")
    except Exception as e:
        print(f"Ошибка загрузки БД: {e}")
        users = {}

def save_db():
    with open('db_vk.json', 'w', encoding='utf-8') as f:
        json.dump(users, f, indent=4, ensure_ascii=False)

load_db()

def get_user(user_id):
    user_id = str(user_id)
    if user_id not in users:
        users[user_id] = {
            "balance_ls": 1_000_000,
            "balance_obf": 0,
            "vip": "Нет",
            "vip_until": None,
            "muted": False,
            "banned": False,
            "games_played": 0,
            "daily_bonus_time": None,
            "bonus_time": None,
            "last_chest_time": None,
            "admin": False,
            "car": None,
            "car_plates": [],
            "rental_car": None,
            "bank_deposit": {"amount": 0, "days_left": 0, "start_date": None, "percent": 5, "last_update": None},
            "container_claimed": False,
            "container_date": None,
            "taxi_cooldown": None,
            "achievements": [],
            "daily_quests": {"date": None, "completed": False, "reward_taken": False},
            "referrer": None,
            "referrals": [],
            "ref_earned_ls": 0,
            "ref_earned_obf": 0,
            "business": None,
            "business_level": 1,
            "business_income": 0,
            "last_collect": None,
            "business_stats": {"total_earned": 0, "total_collects": 0},
            "car_discount": 0
        }
        save_db()
    return users[user_id]

# ==================== СИСТЕМА ИВЕНТОВ ====================
def generate_many_tasks():
    tasks = {}
    for i in range(1, 21):
        tasks[f"games_{i}"] = {
            "name": f"Сыграть {i*5} игр",
            "type": "games",
            "target": i*5,
            "reward": {"type": "ls", "amount": 50000 * i}
        }
    for i in range(1, 21):
        tasks[f"earn_{i}"] = {
            "name": f"Заработать {i*100_000} LS",
            "type": "earn",
            "target": i*100_000,
            "reward": {"type": "obf", "amount": i*2}
        }
    for i in range(1, 11):
        tasks[f"referral_{i}"] = {
            "name": f"Пригласить {i} рефералов",
            "type": "referral",
            "target": i,
            "reward": {"type": "vip", "vip_level": "Silver", "days": i}
        }
    for i in range(1, 11):
        tasks[f"transfer_{i}"] = {
            "name": f"Перевести {i*50_000} LS другим",
            "type": "transfer",
            "target": i*50_000,
            "reward": {"type": "ls", "amount": 25000 * i}
        }
    for i in range(1, 11):
        tasks[f"business_{i}"] = {
            "name": f"Собрать доход с бизнеса {i} раз",
            "type": "business_collect",
            "target": i,
            "reward": {"type": "obf", "amount": i*5}
        }
    return tasks

def load_event():
    with open('event_vk.json', 'r', encoding='utf-8') as f:
        return json.load(f)

def save_event(data):
    with open('event_vk.json', 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

def update_event_progress(user_id, task_type, value):
    event_data = load_event()
    if not event_data.get('active', False):
        return
    user_id_str = str(user_id)
    tasks = event_data.get('tasks', {})
    user_progress = event_data.setdefault('user_progress', {}).setdefault(user_id_str, {})
    changed = False
    for task_name, task_info in tasks.items():
        if task_info.get('type') == task_type and not user_progress.get(task_name, False):
            current = user_progress.get(task_name + '_progress', 0)
            new_progress = current + value
            if new_progress >= task_info['target']:
                user_progress[task_name] = True
                reward = task_info['reward']
                user = get_user(user_id)
                if reward['type'] == 'ls':
                    user['balance_ls'] += reward['amount']
                    send_msg(int(user_id), f"🎉 Ивент: задание '{task_info['name']}' выполнено! +{format_number(reward['amount'])} LS")
                elif reward['type'] == 'obf':
                    user['balance_obf'] += reward['amount']
                    send_msg(int(user_id), f"🎉 Ивент: задание '{task_info['name']}' выполнено! +{reward['amount']} ОБФ")
                elif reward['type'] == 'vip':
                    user['vip'] = reward['vip_level']
                    user['vip_until'] = (now_moscow() + timedelta(days=reward['days'])).isoformat()
                    send_msg(int(user_id), f"🎉 Ивент: задание '{task_info['name']}' выполнено! Вы получили VIP {reward['vip_level']} на {reward['days']} дней!")
                save_db()
            else:
                user_progress[task_name + '_progress'] = new_progress
            changed = True
    if changed:
        save_event(event_data)

def check_event_expired():
    event_data = load_event()
    if event_data.get('active') and event_data.get('end_date'):
        if now_moscow() > datetime.fromisoformat(event_data['end_date']):
            event_data['active'] = False
            save_event(event_data)

# ==================== ЧЕКОВАЯ КНИЖКА ====================
def load_checks():
    with open('checks_vk.json', 'r', encoding='utf-8') as f:
        return json.load(f)

def save_checks(checks):
    with open('checks_vk.json', 'w', encoding='utf-8') as f:
        json.dump(checks, f, indent=4, ensure_ascii=False)

# ==================== КЛАВИАТУРЫ ====================
def main_menu_vk():
    keyboard = VkKeyboard(one_time=False)
    keyboard.add_button('👤 Профиль', color=VkKeyboardColor.PRIMARY)
    keyboard.add_button('🎲 Игры', color=VkKeyboardColor.PRIMARY)
    keyboard.add_line()
    keyboard.add_button('🛒 Донат', color=VkKeyboardColor.POSITIVE)
    keyboard.add_button('🏎️ Автосалон', color=VkKeyboardColor.POSITIVE)
    keyboard.add_line()
    keyboard.add_button('🏦 Банк', color=VkKeyboardColor.PRIMARY)
    keyboard.add_button('🎁 Контейнер', color=VkKeyboardColor.PRIMARY)
    keyboard.add_line()
    keyboard.add_button('📜 Достижения', color=VkKeyboardColor.SECONDARY)
    keyboard.add_button('📋 Ежедневные задания', color=VkKeyboardColor.SECONDARY)
    keyboard.add_line()
    keyboard.add_button('🤝 Рефералы', color=VkKeyboardColor.POSITIVE)
    keyboard.add_button('💼 Бизнес', color=VkKeyboardColor.POSITIVE)
    keyboard.add_line()
    keyboard.add_button('📒 Чековая книжка', color=VkKeyboardColor.SECONDARY)
    keyboard.add_button('💥 Краш', color=VkKeyboardColor.NEGATIVE)
    keyboard.add_line()
    keyboard.add_button('💰 Бонусы', color=VkKeyboardColor.PRIMARY)
    keyboard.add_button('🎉 Ивент', color=VkKeyboardColor.PRIMARY)
    keyboard.add_line()
    keyboard.add_button('✅ Проверить подписку', color=VkKeyboardColor.PRIMARY)
    keyboard.add_button('🏆 Топ', color=VkKeyboardColor.SECONDARY)
    return keyboard

def games_menu_vk():
    keyboard = VkKeyboard(one_time=False)
    keyboard.add_button('🎰 Рулетка', color=VkKeyboardColor.PRIMARY)
    keyboard.add_button('💎 Дабл', color=VkKeyboardColor.PRIMARY)
    keyboard.add_line()
    keyboard.add_button('🎲 Кости', color=VkKeyboardColor.PRIMARY)
    keyboard.add_button('🎰 Слоты', color=VkKeyboardColor.PRIMARY)
    keyboard.add_line()
    keyboard.add_button('✊ КНБ', color=VkKeyboardColor.SECONDARY)
    keyboard.add_button('🔢 Угадай', color=VkKeyboardColor.SECONDARY)
    keyboard.add_line()
    keyboard.add_button('🏀 Баскетбол', color=VkKeyboardColor.POSITIVE)
    keyboard.add_button('⚽ Футбол', color=VkKeyboardColor.POSITIVE)
    keyboard.add_line()
    keyboard.add_button('🪙 Монетка', color=VkKeyboardColor.SECONDARY)
    keyboard.add_button('🃏 Блэкджек', color=VkKeyboardColor.SECONDARY)
    keyboard.add_line()
    keyboard.add_button('⬆️⬇️ Выше-ниже', color=VkKeyboardColor.PRIMARY)
    keyboard.add_button('📦 Кейсы', color=VkKeyboardColor.POSITIVE)
    keyboard.add_line()
    keyboard.add_button('🎲 Покер x2', color=VkKeyboardColor.PRIMARY)
    keyboard.add_button('🎡 Колесо удачи x2', color=VkKeyboardColor.PRIMARY)
    keyboard.add_line()
    keyboard.add_button('🎣 Рыбалка x2', color=VkKeyboardColor.PRIMARY)
    keyboard.add_button('🔙 Назад', color=VkKeyboardColor.SECONDARY)
    return keyboard

def donate_menu_vk():
    keyboard = VkKeyboard(one_time=False)
    keyboard.add_button('💎 Купить VIP', color=VkKeyboardColor.POSITIVE)
    keyboard.add_button('💰 Купить LS за ОБФ', color=VkKeyboardColor.POSITIVE)
    keyboard.add_line()
    keyboard.add_button('🚀 Ускоритель бизнеса', color=VkKeyboardColor.PRIMARY)
    keyboard.add_button('🎫 Скидка на авто 20%', color=VkKeyboardColor.PRIMARY)
    keyboard.add_line()
    keyboard.add_button('🔙 Назад', color=VkKeyboardColor.SECONDARY)
    return keyboard

def check_menu_vk():
    keyboard = VkKeyboard(one_time=False)
    keyboard.add_button('📝 Создать чек', color=VkKeyboardColor.POSITIVE)
    keyboard.add_button('📋 Мои чеки', color=VkKeyboardColor.PRIMARY)
    keyboard.add_line()
    keyboard.add_button('🔙 Назад', color=VkKeyboardColor.SECONDARY)
    return keyboard

# ==================== ОБРАБОТЧИКИ ИГР ====================
def handle_roulette(user_id, peer_id, text, user):
    parts = text.split()
    if len(parts) != 3:
        send_msg(peer_id, "❌ Формат: рулетка [сумма] [число 1-36]\nПример: рулетка 1000 7")
        return
    try:
        bet = parse_amount(parts[1])
        if bet is None:
            bet = user['balance_ls']
        number = int(parts[2])
    except:
        send_msg(peer_id, "❌ Неверные данные")
        return
    if bet < 1 or number < 1 or number > 36:
        send_msg(peer_id, "❌ Ставка от 1 LS, число от 1 до 36")
        return
    if user['balance_ls'] < bet:
        send_msg(peer_id, "❌ Недостаточно LS")
        return
    
    user['balance_ls'] -= bet
    winning_number = random.randint(1, 36)
    if number == winning_number:
        win = int(bet * 30 * get_vip_multiplier(user))
        user['balance_ls'] += win
        add_game_played(user_id)
        send_msg(peer_id, f"🎰 РУЛЕТКА\nВыпало число: {winning_number}\n✅ ВЫ ВЫИГРАЛИ +{format_number(win)} LS!")
    else:
        add_game_played(user_id)
        send_msg(peer_id, f"🎰 РУЛЕТКА\nВыпало число: {winning_number}\n❌ ВЫ ПРОИГРАЛИ -{format_number(bet)} LS")
    save_db()

def handle_double(user_id, peer_id, text, user):
    parts = text.split()
    if len(parts) != 3:
        send_msg(peer_id, "❌ Формат: дабл [сумма] [2/3/5]\nПример: дабл 1000 3")
        return
    try:
        bet = parse_amount(parts[1])
        if bet is None:
            bet = user['balance_ls']
        choice = int(parts[2])
    except:
        send_msg(peer_id, "❌ Неверные данные")
        return
    if bet < 1 or choice not in [2,3,5]:
        send_msg(peer_id, "❌ Ставка от 1 LS, выбор: 2, 3 или 5")
        return
    if user['balance_ls'] < bet:
        send_msg(peer_id, "❌ Недостаточно LS")
        return
    
    user['balance_ls'] -= bet
    possible = [2,3,5]
    result = random.choice(possible)
    if choice == result:
        win = int(bet * result * (1.1 if user['vip'] in ["Gold","Premium"] else 1.0))
        user['balance_ls'] += win
        add_game_played(user_id)
        send_msg(peer_id, f"💎 ДАБЛ\nМножитель: x{result}\n✅ ВЫ ВЫИГРАЛИ +{format_number(win)} LS!")
    else:
        add_game_played(user_id)
        send_msg(peer_id, f"💎 ДАБЛ\nМножитель: x{result}\n❌ ВЫ ПРОИГРАЛИ -{format_number(bet)} LS")
    save_db()

def handle_slots(user_id, peer_id, text, user):
    parts = text.split()
    if len(parts) != 2:
        send_msg(peer_id, "❌ Формат: слоты [сумма]\nПример: слоты 500")
        return
    try:
        bet = parse_amount(parts[1])
        if bet is None:
            bet = user['balance_ls']
    except:
        send_msg(peer_id, "❌ Неверная сумма")
        return
    if bet < 100:
        send_msg(peer_id, "❌ Минимальная ставка 100 LS")
        return
    if user['balance_ls'] < bet:
        send_msg(peer_id, "❌ Недостаточно LS")
        return
    
    user['balance_ls'] -= bet
    reel = ['🍒', '🍋', '🍊', '🍉', '⭐', '💎']
    result = [random.choice(reel) for _ in range(3)]
    line = " | ".join(result)
    win = 0
    if result[0] == result[1] == result[2]:
        win = bet * 10
    elif result[0] == result[1] or result[1] == result[2] or result[0] == result[2]:
        win = bet * 2
    if win > 0:
        user['balance_ls'] += win
        add_game_played(user_id)
        send_msg(peer_id, f"🎰 СЛОТЫ\n{line}\n✅ ВЫИГРЫШ +{format_number(win)} LS!")
    else:
        add_game_played(user_id)
        send_msg(peer_id, f"🎰 СЛОТЫ\n{line}\n❌ ПРОИГРЫШ -{format_number(bet)} LS")
    save_db()

def handle_rps(user_id, peer_id, text, user):
    parts = text.split()
    if len(parts) != 3:
        send_msg(peer_id, "❌ Формат: кнб [камень/ножницы/бумага] [сумма]\nПример: кнб камень 500")
        return
    choice = parts[1].lower()
    if choice not in ['камень', 'ножницы', 'бумага']:
        send_msg(peer_id, "❌ Выберите: камень, ножницы или бумага")
        return
    try:
        bet = parse_amount(parts[2])
        if bet is None:
            bet = user['balance_ls']
    except:
        send_msg(peer_id, "❌ Неверная сумма")
        return
    if bet < 50:
        send_msg(peer_id, "❌ Минимальная ставка 50 LS")
        return
    if user['balance_ls'] < bet:
        send_msg(peer_id, "❌ Недостаточно LS")
        return
    
    user['balance_ls'] -= bet
    bot_choice = random.choice(['камень', 'ножницы', 'бумага'])
    win = False
    if (choice == 'камень' and bot_choice == 'ножницы') or \
       (choice == 'ножницы' and bot_choice == 'бумага') or \
       (choice == 'бумага' and bot_choice == 'камень'):
        win = True
    if win:
        win_amount = bet * 2
        user['balance_ls'] += win_amount
        add_game_played(user_id)
        send_msg(peer_id, f"✊ КНБ\nВаш выбор: {choice}\nВыбор бота: {bot_choice}\n✅ ВЫИГРЫШ +{format_number(win_amount)} LS")
    else:
        add_game_played(user_id)
        send_msg(peer_id, f"✊ КНБ\nВаш выбор: {choice}\nВыбор бота: {bot_choice}\n❌ ПРОИГРЫШ -{format_number(bet)} LS")
    save_db()

def handle_guess(user_id, peer_id, text, user):
    parts = text.split()
    if len(parts) != 3:
        send_msg(peer_id, "❌ Формат: угадай [число 1-10] [сумма]\nПример: угадай 7 500")
        return
    try:
        guess = int(parts[1])
        bet = parse_amount(parts[2])
        if bet is None:
            bet = user['balance_ls']
    except:
        send_msg(peer_id, "❌ Неверные данные")
        return
    if guess < 1 or guess > 10:
        send_msg(peer_id, "❌ Число от 1 до 10")
        return
    if bet < 100:
        send_msg(peer_id, "❌ Минимальная ставка 100 LS")
        return
    if user['balance_ls'] < bet:
        send_msg(peer_id, "❌ Недостаточно LS")
        return
    
    user['balance_ls'] -= bet
    secret = random.randint(1, 10)
    if guess == secret:
        win = bet * 5
        user['balance_ls'] += win
        add_game_played(user_id)
        send_msg(peer_id, f"🔢 УГАДАЙ ЧИСЛО\nЗагадано: {secret}\n✅ ВЫИГРЫШ +{format_number(win)} LS")
    else:
        add_game_played(user_id)
        send_msg(peer_id, f"🔢 УГАДАЙ ЧИСЛО\nЗагадано: {secret}\n❌ ПРОИГРЫШ -{format_number(bet)} LS")
    save_db()

def handle_basketball(user_id, peer_id, text, user):
    parts = text.split()
    if len(parts) != 2:
        send_msg(peer_id, "❌ Формат: баскетбол [сумма]\nПример: баскетбол 500")
        return
    try:
        bet = parse_amount(parts[1])
        if bet is None:
            bet = user['balance_ls']
    except:
        send_msg(peer_id, "❌ Неверная сумма")
        return
    if bet < 100:
        send_msg(peer_id, "❌ Минимальная ставка 100 LS")
        return
    if user['balance_ls'] < bet:
        send_msg(peer_id, "❌ Недостаточно LS")
        return
    
    user['balance_ls'] -= bet
    vip_boost = get_vip_game_boost(user)
    success_prob = 0.4 * vip_boost
    success = random.random() < success_prob
    if success:
        win = int(bet * 2.05)
        user['balance_ls'] += win
        add_game_played(user_id)
        send_msg(peer_id, f"🏀 БАСКЕТБОЛ\n✅ ПОПАДАНИЕ! +{format_number(win)} LS")
    else:
        add_game_played(user_id)
        send_msg(peer_id, f"🏀 БАСКЕТБОЛ\n❌ МИМО -{format_number(bet)} LS")
    save_db()

def handle_football(user_id, peer_id, text, user):
    parts = text.split()
    if len(parts) != 2:
        send_msg(peer_id, "❌ Формат: футбол [сумма]\nПример: футбол 500")
        return
    try:
        bet = parse_amount(parts[1])
        if bet is None:
            bet = user['balance_ls']
    except:
        send_msg(peer_id, "❌ Неверная сумма")
        return
    if bet < 100:
        send_msg(peer_id, "❌ Минимальная ставка 100 LS")
        return
    if user['balance_ls'] < bet:
        send_msg(peer_id, "❌ Недостаточно LS")
        return
    
    user['balance_ls'] -= bet
    vip_boost = get_vip_game_boost(user)
    success_prob = 0.3 * vip_boost
    success = random.random() < success_prob
    if success:
        win = int(bet * 2.05)
        user['balance_ls'] += win
        add_game_played(user_id)
        send_msg(peer_id, f"⚽ ФУТБОЛ\n✅ ГОЛ! +{format_number(win)} LS")
    else:
        add_game_played(user_id)
        send_msg(peer_id, f"⚽ ФУТБОЛ\n❌ СЕЙВ -{format_number(bet)} LS")
    save_db()

def handle_coin(user_id, peer_id, text, user):
    parts = text.split()
    if len(parts) != 3:
        send_msg(peer_id, "❌ Формат: монетка [орёл/решка] [сумма]\nПример: монетка орёл 500")
        return
    choice = parts[1].lower()
    if choice not in ['орёл', 'решка']:
        send_msg(peer_id, "❌ Выберите: орёл или решка")
        return
    try:
        bet = parse_amount(parts[2])
        if bet is None:
            bet = user['balance_ls']
    except:
        send_msg(peer_id, "❌ Неверная сумма")
        return
    if bet < 100:
        send_msg(peer_id, "❌ Минимальная ставка 100 LS")
        return
    if user['balance_ls'] < bet:
        send_msg(peer_id, "❌ Недостаточно LS")
        return
    
    user['balance_ls'] -= bet
    result = random.choice(['орёл', 'решка'])
    if choice == result:
        win = bet * 2
        user['balance_ls'] += win
        add_game_played(user_id)
        send_msg(peer_id, f"🪙 МОНЕТКА\nВыпал: {result}\n✅ ВЫИГРЫШ +{format_number(win)} LS")
    else:
        add_game_played(user_id)
        send_msg(peer_id, f"🪙 МОНЕТКА\nВыпал: {result}\n❌ ПРОИГРЫШ -{format_number(bet)} LS")
    save_db()

def handle_blackjack(user_id, peer_id, text, user):
    parts = text.split()
    if len(parts) != 2:
        send_msg(peer_id, "❌ Формат: блэкджек [сумма]\nПример: блэкджек 1000")
        return
    try:
        bet = parse_amount(parts[1])
        if bet is None:
            bet = user['balance_ls']
    except:
        send_msg(peer_id, "❌ Неверная сумма")
        return
    if bet < 500:
        send_msg(peer_id, "❌ Минимальная ставка 500 LS")
        return
    if user['balance_ls'] < bet:
        send_msg(peer_id, "❌ Недостаточно LS")
        return
    
    user['balance_ls'] -= bet
    player_cards = [random.randint(1,10), random.randint(1,10)]
    bot_cards = [random.randint(1,10), random.randint(1,10)]
    player_sum = sum(player_cards)
    bot_sum = sum(bot_cards)
    if player_sum > bot_sum:
        win = bet * 2
        user['balance_ls'] += win
        add_game_played(user_id)
        send_msg(peer_id, f"🃏 БЛЭКДЖЕК\nВаши карты: {player_cards} (сумма {player_sum})\nКарты бота: {bot_cards} (сумма {bot_sum})\n✅ ВЫИГРЫШ +{format_number(win)} LS")
    else:
        add_game_played(user_id)
        send_msg(peer_id, f"🃏 БЛЭКДЖЕК\nВаши карты: {player_cards} (сумма {player_sum})\nКарты бота: {bot_cards} (сумма {bot_sum})\n❌ ПРОИГРЫШ -{format_number(bet)} LS")
    save_db()

def handle_higher_lower(user_id, peer_id, text, user):
    parts = text.split()
    if len(parts) != 3:
        send_msg(peer_id, "❌ Формат: вн [сумма] [больше/меньше/равно]\nПример: вн 1000 больше")
        return
    try:
        bet = parse_amount(parts[1])
        if bet is None:
            bet = user['balance_ls']
        choice = parts[2].lower()
    except:
        send_msg(peer_id, "❌ Неверные данные")
        return
    if bet < 100:
        send_msg(peer_id, "❌ Минимальная ставка 100 LS")
        return
    if choice not in ['больше', 'меньше', 'равно']:
        send_msg(peer_id, "❌ Выберите: больше, меньше или равно")
        return
    if user['balance_ls'] < bet:
        send_msg(peer_id, "❌ Недостаточно LS")
        return
    
    user['balance_ls'] -= bet
    first = random.randint(1,10)
    second = random.randint(1,10)
    win = False
    if choice == 'больше' and second > first:
        win = True
    elif choice == 'меньше' and second < first:
        win = True
    elif choice == 'равно' and second == first:
        win = True
    if win:
        win_amount = int(bet * 2.5)
        user['balance_ls'] += win_amount
        add_game_played(user_id)
        send_msg(peer_id, f"⬆️⬇️ ВЫШЕ-НИЖЕ\nПервое: {first}, Второе: {second}\n✅ ВЫИГРЫШ +{format_number(win_amount)} LS")
    else:
        add_game_played(user_id)
        send_msg(peer_id, f"⬆️⬇️ ВЫШЕ-НИЖЕ\nПервое: {first}, Второе: {second}\n❌ ПРОИГРЫШ -{format_number(bet)} LS")
    save_db()

def handle_poker(user_id, peer_id, text, user):
    parts = text.split()
    if len(parts) != 2:
        send_msg(peer_id, "❌ Формат: покер [сумма]\nПример: покер 500")
        return
    try:
        bet = parse_amount(parts[1])
        if bet is None:
            bet = user['balance_ls']
    except:
        send_msg(peer_id, "❌ Неверная сумма")
        return
    if bet < 100:
        send_msg(peer_id, "❌ Минимальная ставка 100 LS")
        return
    if user['balance_ls'] < bet:
        send_msg(peer_id, "❌ Недостаточно LS")
        return
    
    user['balance_ls'] -= bet
    player_cards = [random.randint(1,10), random.randint(1,10)]
    bot_cards = [random.randint(1,10), random.randint(1,10)]
    player_sum = sum(player_cards)
    bot_sum = sum(bot_cards)
    if player_sum > bot_sum:
        win = bet * 2
        user['balance_ls'] += win
        add_game_played(user_id)
        send_msg(peer_id, f"🎲 ПОКЕР x2\nВаши карты: {player_cards} ({player_sum})\nКарты бота: {bot_cards} ({bot_sum})\n✅ ВЫИГРЫШ +{format_number(win)} LS")
    else:
        add_game_played(user_id)
        send_msg(peer_id, f"🎲 ПОКЕР x2\nВаши карты: {player_cards} ({player_sum})\nКарты бота: {bot_cards} ({bot_sum})\n❌ ПРОИГРЫШ -{format_number(bet)} LS")
    save_db()

def handle_wheel(user_id, peer_id, text, user):
    parts = text.split()
    if len(parts) != 2:
        send_msg(peer_id, "❌ Формат: колесо [сумма]\nПример: колесо 500")
        return
    try:
        bet = parse_amount(parts[1])
        if bet is None:
            bet = user['balance_ls']
    except:
        send_msg(peer_id, "❌ Неверная сумма")
        return
    if bet < 100:
        send_msg(peer_id, "❌ Минимальная ставка 100 LS")
        return
    if user['balance_ls'] < bet:
        send_msg(peer_id, "❌ Недостаточно LS")
        return
    
    user['balance_ls'] -= bet
    sectors = ["🍒", "🍋", "🍊", "🍉", "⭐", "7️⃣"]
    result = random.choice(sectors)
    if result == "7️⃣":
        win = bet * 2
        user['balance_ls'] += win
        add_game_played(user_id)
        send_msg(peer_id, f"🎡 КОЛЕСО УДАЧИ x2\nВыпало: {result}\n✅ ВЫИГРЫШ +{format_number(win)} LS")
    else:
        add_game_played(user_id)
        send_msg(peer_id, f"🎡 КОЛЕСО УДАЧИ x2\nВыпало: {result}\n❌ ПРОИГРЫШ -{format_number(bet)} LS")
    save_db()

def handle_fishing(user_id, peer_id, text, user):
    parts = text.split()
    if len(parts) != 2:
        send_msg(peer_id, "❌ Формат: рыбалка [сумма]\nПример: рыбалка 500")
        return
    try:
        bet = parse_amount(parts[1])
        if bet is None:
            bet = user['balance_ls']
    except:
        send_msg(peer_id, "❌ Неверная сумма")
        return
    if bet < 100:
        send_msg(peer_id, "❌ Минимальная ставка 100 LS")
        return
    if user['balance_ls'] < bet:
        send_msg(peer_id, "❌ Недостаточно LS")
        return
    
    user['balance_ls'] -= bet
    if random.random() < 0.5:
        win = bet * 2
        user['balance_ls'] += win
        add_game_played(user_id)
        send_msg(peer_id, f"🎣 РЫБАЛКА x2\n🐟 Вы поймали рыбу! +{format_number(win)} LS")
    else:
        add_game_played(user_id)
        send_msg(peer_id, f"🎣 РЫБАЛКА x2\n❌ Рыба сорвалась -{format_number(bet)} LS")
    save_db()

def handle_crash(user_id, peer_id, text, user):
    parts = text.split()
    if len(parts) != 2:
        send_msg(peer_id, "❌ Формат: краш [сумма]\nПример: краш 500")
        return
    try:
        bet = parse_amount(parts[1])
        if bet is None:
            bet = user['balance_ls']
    except:
        send_msg(peer_id, "❌ Неверная сумма")
        return
    if bet < 100:
        send_msg(peer_id, "❌ Минимальная ставка 100 LS")
        return
    if user['balance_ls'] < bet:
        send_msg(peer_id, "❌ Недостаточно LS")
        return
    
    user['balance_ls'] -= bet
    vip_boost = get_vip_crash_boost(user)
    multiplier = random.uniform(1.1, 8.0) * (1 + (1 - vip_boost) * 0.5)
    if multiplier > 8.0:
        multiplier = 8.0
    if random.random() < 0.4:
        win = int(bet * multiplier)
        user['balance_ls'] += win
        add_game_played(user_id)
        send_msg(peer_id, f"💥 КРАШ\nМножитель: x{multiplier:.2f}\n✅ ВЫ ЗАБРАЛИ ВЫИГРЫШ! +{format_number(win)} LS")
    else:
        add_game_played(user_id)
        send_msg(peer_id, f"💥 КРАШ\n❌ РАКЕТА ВЗОРВАЛАСЬ! -{format_number(bet)} LS")
    save_db()

def handle_case(user_id, peer_id, user):
    cost = 50
    if user['balance_obf'] < cost:
        send_msg(peer_id, f"❌ Недостаточно ОБФ. Нужно {cost} ОБФ")
        return
    user['balance_obf'] -= cost
    prize_type = random.choices(['ls', 'obf', 'vip'], weights=[70,20,10])[0]
    if prize_type == 'ls':
        amount = random.randint(10000, 500000)
        user['balance_ls'] += amount
        send_msg(peer_id, f"📦 КЕЙС\n🎁 Вы получили {format_number(amount)} LS!")
    elif prize_type == 'obf':
        amount = random.randint(5, 50)
        user['balance_obf'] += amount
        send_msg(peer_id, f"📦 КЕЙС\n💎 Вы получили {amount} ОБФ!")
    else:
        vip_days = random.choice([1,3,7])
        user['vip'] = "Silver"
        user['vip_until'] = (now_moscow() + timedelta(days=vip_days)).isoformat()
        send_msg(peer_id, f"📦 КЕЙС\n👑 Вы получили VIP Silver на {vip_days} дней!")
    save_db()

# ==================== ОСНОВНОЙ ОБРАБОТЧИК ====================
@require_subscription
@not_banned
@not_muted
def handle_message(event):
    if not hasattr(event.obj.message, 'get') or not event.obj.message.get('text'):
        return
    
    user_id = event.obj.message['from_id']
    peer_id = event.obj.message['peer_id']
    text = event.obj.message.get('text', '').lower().strip()
    user = get_user(user_id)
    
    check_vip_expired(user_id)
    
    # ГЛАВНОЕ МЕНЮ
    if text in ['начать', 'меню', 'start', 'старт', 'привет', 'привет!']:
        welcome_text = f"""🚀 ДОБРО ПОЖАЛОВАТЬ В ИГРОВОЙ БОТ!

💰 Баланс: {format_number(user['balance_ls'])} LS | {user['balance_obf']} ОБФ
💎 VIP статус: {user['vip']}

Используйте кнопки ниже для навигации.
📢 Новости: {GROUP_LINK}
👑 Владелец: {OWNER_LINK}"""
        send_msg(peer_id, welcome_text, keyboard=main_menu_vk())
        return
    
    if text == '🔙 назад':
        send_msg(peer_id, "⬅️ Главное меню:", keyboard=main_menu_vk())
        return
    
    if text in ['профиль', 'б', '👤 профиль']:
        car_info = "Нет машины"
        if user.get('car'):
            car_info = f"{user['car']['name']}"
        elif user.get('rental_car'):
            try:
                if now_moscow() < datetime.fromisoformat(user['rental_car']['expires']):
                    car_info = f"{user['rental_car']['name']} (аренда)"
            except:
                pass
        profile_text = f"""👤 <b>ПРОФИЛЬ ИГРОКА</b>
🆔 {get_user_display(user_id)}
💎 VIP: <b>{user['vip']}</b>
💰 LS: <b>{format_number(user['balance_ls'])}</b>
💎 ОБФ: <b>{user['balance_obf']}</b>
🎲 Игр сыграно: <b>{user['games_played']}</b>
🚗 Машина: <b>{car_info}</b>
🏦 Депозит: <b>{format_number(user['bank_deposit']['amount'])} LS</b> (осталось дней: {user['bank_deposit']['days_left']})
🤝 Рефералов: <b>{len(user.get('referrals', []))}</b>
💼 Бизнес: <b>{user.get('business', 'Нет')}</b>"""
        send_msg(peer_id, profile_text, keyboard=main_menu_vk())
        return
    
    if text == '💰 бонусы' or text == 'бонусы':
        daily = "доступен" if can_get_daily_bonus(user_id) else "недоступен"
        hourly = "доступен" if can_get_bonus(user_id) else "недоступен"
        
        if user['daily_bonus_time']:
            last_daily = datetime.fromisoformat(user['daily_bonus_time'])
            next_daily = last_daily + timedelta(hours=24)
            remain_daily = next_daily - now_moscow()
            daily_time = f"{remain_daily.seconds//3600}ч {(remain_daily.seconds%3600)//60}мин" if remain_daily.total_seconds() > 0 else "0"
        else:
            daily_time = "сразу"
        
        if user['bonus_time']:
            last_hour = datetime.fromisoformat(user['bonus_time'])
            next_hour = last_hour + timedelta(hours=1)
            remain_hour = next_hour - now_moscow()
            hourly_time = f"{remain_hour.seconds//60}мин" if remain_hour.total_seconds() > 0 else "0"
        else:
            hourly_time = "сразу"
        
        send_msg(peer_id, f"📅 БОНУСЫ\n\n🎁 Ежедневный (150k LS): {daily}\n⏳ до следующего: {daily_time}\n\n⏰ Часовой (50k LS): {hourly}\n⏳ до следующего: {hourly_time}\n\nКоманды: ежедневный / часовой", keyboard=main_menu_vk())
        return
    
    if text == 'ежедневный':
        if can_get_daily_bonus(user_id):
            user['balance_ls'] += 150_000
            user['daily_bonus_time'] = now_moscow().isoformat()
            save_db()
            send_msg(peer_id, "✅ Ежедневный бонус: +150 000 LS")
            update_event_progress(user_id, "earn", 150_000)
        else:
            send_msg(peer_id, "❌ Ежедневный бонус ещё не доступен")
        return
    
    if text == 'часовой':
        if can_get_bonus(user_id):
            user['balance_ls'] += 50_000
            user['bonus_time'] = now_moscow().isoformat()
            save_db()
            send_msg(peer_id, "✅ Часовой бонус: +50 000 LS")
            update_event_progress(user_id, "earn", 50_000)
        else:
            send_msg(peer_id, "❌ Часовой бонус ещё не доступен")
        return
    
    if text == '🎲 игры':
        send_msg(peer_id, "🎲 ВЫБЕРИТЕ ИГРУ:\n\n• Рулетка: рулетка [сумма] [число]\n• Дабл: дабл [сумма] [2/3/5]\n• Слоты: слоты [сумма]\n• КНБ: кнб [камень/ножницы/бумага] [сумма]\n• Угадай: угадай [1-10] [сумма]\n• Баскетбол: баскетбол [сумма]\n• Футбол: футбол [сумма]\n• Монетка: монетка [орёл/решка] [сумма]\n• Блэкджек: блэкджек [сумма]\n• Выше-ниже: вн [сумма] [больше/меньше/равно]\n• Покер x2: покер [сумма]\n• Колесо x2: колесо [сумма]\n• Рыбалка x2: рыбалка [сумма]\n• Краш: краш [сумма]\n• Кейсы: кейс", keyboard=games_menu_vk())
        return
    
    if text.startswith('рулетка '):
        handle_roulette(user_id, peer_id, text, user)
        return
    if text.startswith('дабл '):
        handle_double(user_id, peer_id, text, user)
        return
    if text.startswith('слоты '):
        handle_slots(user_id, peer_id, text, user)
        return
    if text.startswith('кнб '):
        handle_rps(user_id, peer_id, text, user)
        return
    if text.startswith('угадай '):
        handle_guess(user_id, peer_id, text, user)
        return
    if text.startswith('баскетбол '):
        handle_basketball(user_id, peer_id, text, user)
        return
    if text.startswith('футбол '):
        handle_football(user_id, peer_id, text, user)
        return
    if text.startswith('монетка '):
        handle_coin(user_id, peer_id, text, user)
        return
    if text.startswith('блэкджек '):
        handle_blackjack(user_id, peer_id, text, user)
        return
    if text.startswith('вн '):
        handle_higher_lower(user_id, peer_id, text, user)
        return
    if text.startswith('покер '):
        handle_poker(user_id, peer_id, text, user)
        return
    if text.startswith('колесо '):
        handle_wheel(user_id, peer_id, text, user)
        return
    if text.startswith('рыбалка '):
        handle_fishing(user_id, peer_id, text, user)
        return
    if text.startswith('краш '):
        handle_crash(user_id, peer_id, text, user)
        return
    if text == 'кейс' or text == '📦 кейсы':
        handle_case(user_id, peer_id, user)
        return
    
    if text == '🛒 донат':
        send_msg(peer_id, "🛒 ДОНАТ-МЕНЮ\n\n💎 VIP статусы дают бонусы к выигрышам и уменьшают шанс взрыва в Краш!\n💰 ОБФ можно получить за выполнение заданий ивента.", keyboard=donate_menu_vk())
        return
    
    if text == '💎 купить vip':
        kb = VkKeyboard(one_time=False)
        kb.add_button('Silver (1д) - 150 ОБФ', color=VkKeyboardColor.PRIMARY)
        kb.add_button('Gold (7д) - 500 ОБФ', color=VkKeyboardColor.PRIMARY)
        kb.add_line()
        kb.add_button('Premium (30д) - 1500 ОБФ', color=VkKeyboardColor.POSITIVE)
        kb.add_button('🔙 Назад', color=VkKeyboardColor.SECONDARY)
        send_msg(peer_id, "💎 ВЫБЕРИ VIP СТАТУС:", keyboard=kb)
        return
    
    if 'silver' in text and '150' in text:
        if user['balance_obf'] >= 150:
            user['balance_obf'] -= 150
            user['vip'] = "Silver"
            user['vip_until'] = (now_moscow() + timedelta(days=1)).isoformat()
            save_db()
            send_msg(peer_id, "✅ VIP Silver куплен на 1 день!", keyboard=donate_menu_vk())
        else:
            send_msg(peer_id, "❌ Недостаточно ОБФ. Нужно 150 ОБФ")
        return
    
    if 'gold' in text and '500' in text:
        if user['balance_obf'] >= 500:
            user['balance_obf'] -= 500
            user['vip'] = "Gold"
            user['vip_until'] = (now_moscow() + timedelta(days=7)).isoformat()
            save_db()
            send_msg(peer_id, "✅ VIP Gold куплен на 7 дней!", keyboard=donate_menu_vk())
        else:
            send_msg(peer_id, "❌ Недостаточно ОБФ. Нужно 500 ОБФ")
        return
    
    if 'premium' in text and '1500' in text:
        if user['balance_obf'] >= 1500:
            user['balance_obf'] -= 1500
            user['vip'] = "Premium"
            user['vip_until'] = (now_moscow() + timedelta(days=30)).isoformat()
            save_db()
            send_msg(peer_id, "✅ VIP Premium куплен на 30 дней!", keyboard=donate_menu_vk())
        else:
            send_msg(peer_id, "❌ Недостаточно ОБФ. Нужно 1500 ОБФ")
        return
    
    if text == '💰 купить ls за обф':
        kb = VkKeyboard(one_time=False)
        kb.add_button('100 000 LS - 10 ОБФ', color=VkKeyboardColor.PRIMARY)
        kb.add_button('500 000 LS - 40 ОБФ', color=VkKeyboardColor.PRIMARY)
        kb.add_line()
        kb.add_button('2 000 000 LS - 150 ОБФ', color=VkKeyboardColor.POSITIVE)
        kb.add_button('🔙 Назад', color=VkKeyboardColor.SECONDARY)
        send_msg(peer_id, "💰 КУПИТЬ LS ЗА ОБФ:", keyboard=kb)
        return
    
    if text == '100 000 ls - 10 обф':
        if user['balance_obf'] >= 10:
            user['balance_obf'] -= 10
            user['balance_ls'] += 100_000
            save_db()
            send_msg(peer_id, "✅ +100 000 LS за 10 ОБФ")
        else:
            send_msg(peer_id, "❌ Недостаточно ОБФ")
        return
    
    if text == '500 000 ls - 40 обф':
        if user['balance_obf'] >= 40:
            user['balance_obf'] -= 40
            user['balance_ls'] += 500_000
            save_db()
            send_msg(peer_id, "✅ +500 000 LS за 40 ОБФ")
        else:
            send_msg(peer_id, "❌ Недостаточно ОБФ")
        return
    
    if text == '2 000 000 ls - 150 обф':
        if user['balance_obf'] >= 150:
            user['balance_obf'] -= 150
            user['balance_ls'] += 2_000_000
            save_db()
            send_msg(peer_id, "✅ +2 000 000 LS за 150 ОБФ")
        else:
            send_msg(peer_id, "❌ Недостаточно ОБФ")
        return
    
    if text == '🚀 ускоритель бизнеса':
        if not user.get('business'):
            send_msg(peer_id, "❌ У вас нет бизнеса. Купите его сначала.")
            return
        if user['balance_obf'] < 50:
            send_msg(peer_id, "❌ Нужно 50 ОБФ")
            return
        last_collect = user.get('last_collect')
        if not last_collect:
            send_msg(peer_id, "❌ Нет накопленного дохода")
            return
        last = datetime.fromisoformat(last_collect)
        hours_passed = (now_moscow() - last).total_seconds() / 3600
        if hours_passed < 1:
            send_msg(peer_id, "❌ Доход ещё не накоплен. Подождите немного.")
            return
        income = user['business_income']
        earned = int(income * hours_passed)
        user['balance_ls'] += earned
        user['last_collect'] = now_moscow().isoformat()
        user['balance_obf'] -= 50
        save_db()
        send_msg(peer_id, f"🚀 Ускоритель бизнеса: +{format_number(earned)} LS (списано 50 ОБФ)")
        return
    
    if text == '🎫 скидка на авто 20%':
        if user['balance_obf'] >= 200:
            user['balance_obf'] -= 200
            user['car_discount'] = 20
            save_db()
            send_msg(peer_id, "✅ Скидка 20% на следующую покупку авто активирована!")
        else:
            send_msg(peer_id, "❌ Нужно 200 ОБФ")
        return
    
    if text == '📜 достижения':
        achievements = {
            "millionaire": {"name": "Миллионер", "desc": "Накопить 1 000 000 LS", "reward": 100000},
            "racer": {"name": "Гонщик", "desc": "Купить машину", "reward": 50000},
            "gambler": {"name": "Азартный", "desc": "Сыграть 10 игр", "reward": 75000},
            "vip_member": {"name": "VIP", "desc": "Купить VIP-статус", "reward": 200},
        }
        ach_text = "🏆 ВАШИ ДОСТИЖЕНИЯ:\n\n"
        for key, ach in achievements.items():
            status = "✅" if key in user.get('achievements', []) else "❌"
            ach_text += f"{status} <b>{ach['name']}</b>: {ach['desc']} (+{format_number(ach['reward'])})\n"
        send_msg(peer_id, ach_text)
        return
    
    if text == '📋 ежедневные задания':
        quest = user.get('daily_quests', {})
        if not quest or quest.get('completed'):
            send_msg(peer_id, "✅ Задание уже выполнено или ещё не появилось.")
            return
        text_q = f"📋 <b>Ежедневное задание</b>\n{quest.get('task', 'Нет задания')}\nПрогресс: {quest.get('progress', 0)}/{quest.get('target', 0)}\nНаграда: {format_number(quest.get('reward', 0))} LS"
        if not quest.get('reward_taken') and quest.get('completed'):
            user['balance_ls'] += quest['reward']
            user['daily_quests']['reward_taken'] = True
            save_db()
            text_q += "\n\n✅ Награда получена!"
        send_msg(peer_id, text_q)
        return
    
    if text == '💼 бизнес':
        kb = VkKeyboard(one_time=False)
        kb.add_button('🏪 Купить бизнес', color=VkKeyboardColor.POSITIVE)
        kb.add_button('📊 Мой бизнес', color=VkKeyboardColor.PRIMARY)
        kb.add_line()
        kb.add_button('💰 Собрать доход', color=VkKeyboardColor.POSITIVE)
        kb.add_button('🔙 Назад', color=VkKeyboardColor.SECONDARY)
        send_msg(peer_id, "💼 УПРАВЛЕНИЕ БИЗНЕСОМ", keyboard=kb)
        return
    
    if text == '🏪 купить бизнес':
        businesses = {
            "Киоск": 500_000,
            "Магазин": 2_000_000,
            "Ресторан": 10_000_000,
            "Отель": 50_000_000,
            "Корпорация": 200_000_000
        }
        biz_text = "🏪 ДОСТУПНЫЕ БИЗНЕСЫ:\n\n"
        for name, price in businesses.items():
            biz_text += f"• {name} — {format_number(price)} LS\nДоход в час: {format_number(price//100)} LS\n\n"
        biz_text += "Купить: купить бизнес [название]\nПример: купить бизнес Ресторан"
        send_msg(peer_id, biz_text)
        return
    
    if text.startswith('купить бизнес '):
        biz_name = text[14:].strip()
        businesses = {
            "киоск": {"price": 500_000, "income": 5_000},
            "магазин": {"price": 2_000_000, "income": 20_000},
            "ресторан": {"price": 10_000_000, "income": 100_000},
            "отель": {"price": 50_000_000, "income": 400_000},
            "корпорация": {"price": 200_000_000, "income": 1_500_000}
        }
        if biz_name.lower() not in businesses:
            send_msg(peer_id, "❌ Бизнес не найден. Доступны: Киоск, Магазин, Ресторан, Отель, Корпорация")
            return
        price = businesses[biz_name.lower()]["price"]
        income = businesses[biz_name.lower()]["income"]
        if user['balance_ls'] < price:
            send_msg(peer_id, f"❌ Недостаточно LS. Нужно {format_number(price)} LS")
            return
        if user.get('business'):
            send_msg(peer_id, "❌ У вас уже есть бизнес. Продажа пока не доступна.")
            return
        user['balance_ls'] -= price
        user['business'] = biz_name
        user['business_income'] = income
        user['last_collect'] = now_moscow().isoformat()
        save_db()
        send_msg(peer_id, f"✅ Вы купили бизнес {biz_name} за {format_number(price)} LS!\nДоход: {format_number(income)} LS/час. Используйте 'Собрать доход' для получения.")
        return
    
    if text == '📊 мой бизнес':
        if not user.get('business'):
            send_msg(peer_id, "❌ У вас нет бизнеса. Купите в разделе 'Купить бизнес'")
            return
        biz = user['business']
        income = user['business_income']
        last_collect = user.get('last_collect')
        if last_collect:
            last = datetime.fromisoformat(last_collect)
            hours_passed = (now_moscow() - last).total_seconds() / 3600
            available = int(income * hours_passed) if hours_passed > 0 else 0
        else:
            available = 0
        stats = user.get('business_stats', {})
        biz_text = f"""🏢 <b>ВАШ БИЗНЕС: {biz}</b>
📈 Уровень: {user.get('business_level', 1)}
💰 Доход в час: {format_number(income)} LS
⏳ Накоплено к сбору: ~{format_number(available)} LS

📊 <b>Статистика:</b>
• Всего заработано: {format_number(stats.get('total_earned', 0))} LS
• Сборов произведено: {stats.get('total_collects', 0)}"""
        send_msg(peer_id, biz_text)
        return
    
    if text == '💰 собрать доход':
        if not user.get('business'):
            send_msg(peer_id, "❌ У вас нет бизнеса")
            return
        last_collect = user.get('last_collect')
        if not last_collect:
            user['last_collect'] = now_moscow().isoformat()
            save_db()
            send_msg(peer_id, "✅ Доход начнёт копиться с этого момента. Приходите через час.")
            return
        last = datetime.fromisoformat(last_collect)
        hours_passed = (now_moscow() - last).total_seconds() / 3600
        if hours_passed < 1:
            minutes_left = int((1 - hours_passed) * 60)
            send_msg(peer_id, f"⏳ До следующего сбора осталось {minutes_left} минут.")
            return
        income = user['business_income']
        earned = int(income * hours_passed)
        user['balance_ls'] += earned
        user['last_collect'] = now_moscow().isoformat()
        stats = user.get('business_stats', {})
        stats['total_earned'] = stats.get('total_earned', 0) + earned
        stats['total_collects'] = stats.get('total_collects', 0) + 1
        user['business_stats'] = stats
        save_db()
        send_msg(peer_id, f"💰 Вы собрали доход с бизнеса: +{format_number(earned)} LS!")
        update_event_progress(user_id, "business_collect", 1)
        return
    
    if text == '🤝 рефералы':
        ref_link = f"https://vk.com/{BOT_DOMAIN}?start=ref_{user_id}"
        ref_text = f"""🌟 <b>РЕФЕРАЛЬНАЯ СИСТЕМА</b> 🌟

👥 Приглашённых друзей: <b>{len(user.get('referrals', []))}</b>
💰 Заработано LS: <b>{format_number(user.get('ref_earned_ls', 0))}</b>
💎 Заработано ОБФ: <b>{user.get('ref_earned_obf', 0)}</b>

🎁 <b>Награда за каждого друга:</b>
• 500 000 LS
• 2 ОБФ

🔗 <b>Ваша реферальная ссылка:</b>
{ref_link}

Поделитесь ссылкой с друзьями и получайте награды!"""
        send_msg(peer_id, ref_text)
        return
    
    if text.startswith('start=ref_'):
        try:
            ref_id = int(text.split('_')[1])
            if str(ref_id) != str(user_id) and ref_id not in user.get('referrals', []):
                user['referrals'].append(ref_id)
                user['ref_earned_ls'] += 500_000
                user['ref_earned_obf'] += 2
                user['balance_ls'] += 500_000
                user['balance_obf'] += 2
                save_db()
                send_msg(peer_id, f"🎉 Вы приняли приглашение!\n+500 000 LS и +2 ОБФ!")
                
                ref_user = get_user(ref_id)
                if user_id not in ref_user.get('referrals', []):
                    ref_user['referrals'].append(user_id)
                    ref_user['ref_earned_ls'] += 500_000
                    ref_user['ref_earned_obf'] += 2
                    ref_user['balance_ls'] += 500_000
                    ref_user['balance_obf'] += 2
                    save_db()
                    try:
                        send_msg(ref_id, f"🎉 По вашей ссылке зарегистрировался новый пользователь!\n+500 000 LS и +2 ОБФ!")
                    except:
                        pass
        except:
            pass
        return
    
    if text == '🏎️ автосалон':
        cars = {
            "Lada Granta": 1_000_000,
            "Hyundai Solaris": 2_500_000,
            "Toyota Camry": 5_000_000,
            "BMW X5": 15_000_000,
            "Mercedes S-Class": 30_000_000,
            "Porsche 911": 50_000_000
        }
        car_text = "🏎️ <b>АВТОСАЛОН</b>\n\n"
        for name, price in cars.items():
            car_text += f"• <b>{name}</b> — {format_number(price)} LS\n"
        car_text += "\nКупить: купить [название]\nАренда: аренда [название] [дни]\nТаксовать: таксовать"
        send_msg(peer_id, car_text)
        return
    
    if text.startswith('купить '):
        car_name = text[7:].strip()
        cars = {k.lower(): (k, v) for k, v in {
            "Lada Granta": 1_000_000,
            "Hyundai Solaris": 2_500_000,
            "Toyota Camry": 5_000_000,
            "BMW X5": 15_000_000,
            "Mercedes S-Class": 30_000_000,
            "Porsche 911": 50_000_000
        }.items()}
        if car_name.lower() not in cars:
            send_msg(peer_id, "❌ Машина не найдена. Доступны: Lada Granta, Hyundai Solaris, Toyota Camry, BMW X5, Mercedes S-Class, Porsche 911")
            return
        full_name, price = cars[car_name.lower()]
        discount = user.get('car_discount', 0)
        if discount > 0:
            price = int(price * (100 - discount) / 100)
            user['car_discount'] = 0
            send_msg(peer_id, f"🏷️ Скидка {discount}% применена!")
        if user['balance_ls'] < price:
            send_msg(peer_id, f"❌ Недостаточно LS. Нужно {format_number(price)} LS")
            return
        if user.get('car'):
            send_msg(peer_id, "❌ У вас уже есть машина. Продажа пока не доступна.")
            return
        user['balance_ls'] -= price
        user['car'] = {"name": full_name, "price": price}
        save_db()
        send_msg(peer_id, f"✅ Вы купили {full_name} за {format_number(price)} LS!\nИспользуйте 'таксовать' для заработка.")
        return
    
    if text.startswith('аренда '):
        parts = text.split()
        if len(parts) < 3:
            send_msg(peer_id, "❌ Формат: аренда [название] [дни]\nПример: аренда toyota camry 3")
            return
        car_name = ' '.join(parts[1:-1])
        try:
            days = int(parts[-1])
        except:
            send_msg(peer_id, "❌ Дни должны быть числом")
            return
        cars = {
            "lada granta": ("Lada Granta", 1_000_000),
            "hyundai solaris": ("Hyundai Solaris", 2_500_000),
            "toyota camry": ("Toyota Camry", 5_000_000),
            "bmw x5": ("BMW X5", 15_000_000),
            "mercedes s-class": ("Mercedes S-Class", 30_000_000),
            "porsche 911": ("Porsche 911", 50_000_000)
        }
        if car_name.lower() not in cars:
            send_msg(peer_id, "❌ Машина не найдена")
            return
        full_name, price = cars[car_name.lower()]
        if days < 1 or days > 30:
            send_msg(peer_id, "❌ Дни от 1 до 30")
            return
        if user.get('car'):
            send_msg(peer_id, "❌ У вас уже есть собственная машина")
            return
        if user.get('rental_car'):
            try:
                if now_moscow() < datetime.fromisoformat(user['rental_car']['expires']):
                    send_msg(peer_id, "❌ У вас уже есть активная аренда")
                    return
            except:
                pass
        price_per_day = price // 100
        total = price_per_day * days
        if user['balance_ls'] < total:
            send_msg(peer_id, f"❌ Недостаточно LS. Нужно {format_number(total)} LS")
            return
        user['balance_ls'] -= total
        user['rental_car'] = {
            "name": full_name,
            "price": price,
            "expires": (now_moscow() + timedelta(days=days)).isoformat()
        }
        save_db()
        expires_str = (now_moscow() + timedelta(days=days)).strftime("%d.%m.%Y %H:%M")
        send_msg(peer_id, f"✅ Арендована {full_name} на {days} дней!\n⏳ Действует до: {expires_str}\n🚖 Теперь можно использовать 'таксовать' для заработка!")
        return
    
    if text == 'таксовать':
        car = None
        if user.get('car'):
            car = user['car']
        elif user.get('rental_car'):
            try:
                if now_moscow() < datetime.fromisoformat(user['rental_car']['expires']):
                    car = user['rental_car']
                else:
                    user['rental_car'] = None
                    save_db()
                    send_msg(peer_id, "❌ Срок аренды истёк. Приобретите или арендуйте машину заново.")
                    return
            except:
                user['rental_car'] = None
                save_db()
                send_msg(peer_id, "❌ Ошибка с арендой. Приобретите или арендуйте машину заново.")
                return
        if not car:
            send_msg(peer_id, "❌ Нет машины. Купите или арендуйте в Автосалоне.")
            return
        last_taxi = user.get('taxi_cooldown')
        if last_taxi:
            try:
                last = datetime.fromisoformat(last_taxi)
                if now_moscow() - last < timedelta(minutes=3):
                    remain = 3 - (now_moscow() - last).total_seconds() / 60
                    send_msg(peer_id, f"❌ Подождите {int(remain)+1} минут перед следующей поездкой.")
                    return
            except:
                pass
        price = car['price']
        if price >= 50_000_000:
            earn = random.randint(50_000, 100_000)
        elif price >= 30_000_000:
            earn = random.randint(40_000, 80_000)
        elif price >= 15_000_000:
            earn = random.randint(30_000, 60_000)
        elif price >= 5_000_000:
            earn = random.randint(20_000, 40_000)
        elif price >= 1_000_000:
            earn = random.randint(10_000, 20_000)
        else:
            earn = random.randint(5_000, 10_000)
        earn = int(earn * get_vip_multiplier(user))
        user['balance_ls'] += earn
        user['taxi_cooldown'] = now_moscow().isoformat()
        save_db()
        send_msg(peer_id, f"🚖 Таксование: +{format_number(earn)} LS!\n✨ VIP бонус: {'активен x' + str(get_vip_multiplier(user)) if user['vip'] != 'Нет' else 'нет'}")
        update_event_progress(user_id, "earn", earn)
        return
    
    if text == '🏦 банк':
        send_msg(peer_id, "🏦 <b>БАНК</b>\nПоложить под процент: банк положить [сумма] [дни]\nПроцент 5% в день (сложный). По истечении срока вы получите сумму + проценты.\nПример: банк положить 10000 7")
        return
    
    if text.startswith('банк положить '):
        parts = text.split()
        if len(parts) != 4:
            send_msg(peer_id, "❌ Формат: банк положить [сумма] [дни]")
            return
        try:
            amount = parse_amount(parts[2])
            if amount is None:
                amount = user['balance_ls']
            days = int(parts[3])
        except:
            send_msg(peer_id, "❌ Неверные данные")
            return
        if amount < 1000 or days < 1 or days > 365:
            send_msg(peer_id, "❌ Сумма от 1000 LS, дни от 1 до 365")
            return
        if user['balance_ls'] < amount:
            send_msg(peer_id, "❌ Недостаточно LS")
            return
        if user['bank_deposit']['amount'] > 0:
            send_msg(peer_id, "❌ У вас уже есть активный депозит. Дождитесь окончания.")
            return
        user['balance_ls'] -= amount
        user['bank_deposit'] = {
            "amount": amount,
            "days_left": days,
            "start_date": now_moscow().isoformat(),
            "percent": 5,
            "last_update": now_moscow().isoformat()
        }
        save_db()
        send_msg(peer_id, f"✅ Депозит {format_number(amount)} LS на {days} дней под 5% в день")
        return
    
    if text == '🎁 контейнер':
        now = now_moscow()
        if not (now.hour == 15 and 0 <= now.minute <= 15):
            send_msg(peer_id, "⏳ Контейнеры доступны только с 15:00 до 15:15 МСК ежедневно.")
            return
        container_date = user.get('container_date')
        if user.get('container_claimed') and container_date:
            try:
                if now.date() == datetime.fromisoformat(container_date).date():
                    send_msg(peer_id, "❌ Сегодня контейнер уже получен. Ждите завтра.")
                    return
            except:
                pass
        prize_type = random.choice(["ls", "obf", "vip_day"])
        if prize_type == "ls":
            amount = random.randint(100_000, 750_000)
            user['balance_ls'] += amount
            send_msg(peer_id, f"🎁 Контейнер: +{format_number(amount)} LS")
            update_event_progress(user_id, "earn", amount)
        elif prize_type == "obf":
            amount = random.randint(100, 1000)
            user['balance_obf'] += amount
            send_msg(peer_id, f"🎁 Контейнер: +{amount} ОБФ")
        else:
            user['vip'] = "Silver"
            user['vip_until'] = (now + timedelta(days=1)).isoformat()
            send_msg(peer_id, "🎁 Контейнер: +1 день VIP Silver!")
        user['container_claimed'] = True
        user['container_date'] = now.isoformat()
        save_db()
        return
    
    if text == '📒 чековая книжка':
        send_msg(peer_id, "📒 <b>Чековая книжка</b>\n\nСоздать чек: /createcheck [сумма] [кол-во активаций]\nПример: /createcheck 50000 10\n\nМои чеки: /mychecks", keyboard=check_menu_vk())
        return
    
    if text.startswith('/createcheck '):
        parts = text.split()
        if len(parts) != 3:
            send_msg(peer_id, "❌ Формат: /createcheck [сумма] [кол-во активаций]")
            return
        try:
            amount = parse_amount(parts[1])
            if amount is None:
                amount = user['balance_ls']
            uses = int(parts[2])
        except:
            send_msg(peer_id, "❌ Неверная сумма или количество")
            return
        if amount < 1000:
            send_msg(peer_id, "❌ Сумма чека должна быть не менее 1000 LS")
            return
        if uses < 1 or uses > 100:
            send_msg(peer_id, "❌ Количество активаций от 1 до 100")
            return
        if user['balance_ls'] < amount * uses:
            send_msg(peer_id, f"❌ Недостаточно LS. Нужно {format_number(amount * uses)} LS")
            return
        import string
        code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
        checks = load_checks()
        checks[code] = {
            "creator": user_id,
            "amount": amount,
            "uses_left": uses,
            "created": now_moscow().isoformat(),
            "activated_by": []
        }
        save_checks(checks)
        user['balance_ls'] -= amount * uses
        save_db()
        send_msg(peer_id, f"📄 <b>Чек создан!</b>\nСумма: {format_number(amount)} LS\nАктиваций: {uses}\nКод: <code>{code}</code>\nИспользуйте: промо чек {code}")
        return
    
    if text == '/mychecks' or text == '📋 мои чеки':
        checks = load_checks()
        my_checks = {code: data for code, data in checks.items() if data['creator'] == user_id}
        if not my_checks:
            send_msg(peer_id, "📭 У вас пока нет созданных чеков.")
            return
        text_c = "📋 <b>Ваши чеки:</b>\n\n"
        for code, data in my_checks.items():
            activated_count = len(data['activated_by'])
            text_c += f"🔹 Код: {code}\n   Сумма: {format_number(data['amount'])} LS\n   Осталось активаций: {data['uses_left']}\n   Активировали: {activated_count} чел.\n\n"
        send_msg(peer_id, text_c)
        return
    
    if text == 'топ' or text == '🏆 топ':
        sorted_users = sorted(users.items(), key=lambda x: x[1]['balance_ls'], reverse=True)[:10]
        top_text = "🏆 ТОП-10 ПО LS:\n\n"
        for i, (uid, data) in enumerate(sorted_users, 1):
            top_text += f"{i}. {get_user_display(int(uid))} — {format_number(data['balance_ls'])} LS\n"
        send_msg(peer_id, top_text)
        return
    
    if text == 'топ обф':
        sorted_users = sorted(users.items(), key=lambda x: x[1]['balance_obf'], reverse=True)[:5]
        top_text = "🏆 ТОП-5 ПО ОБФ:\n\n"
        for i, (uid, data) in enumerate(sorted_users, 1):
            top_text += f"{i}. {get_user_display(int(uid))} — {data['balance_obf']} ОБФ\n"
        send_msg(peer_id, top_text)
        return
    
    if text == '🎉 ивент':
        event_data = load_event()
        if not event_data.get('active'):
            send_msg(peer_id, "🎉 В данный момент нет активного ивента. Следите за новостями!")
            return
        user_progress = event_data.get('user_progress', {}).get(str(user_id), {})
        tasks = event_data.get('tasks', {})
        text_e = "🎉 <b>ТОПОВЫЙ ИВЕНТ</b> 🎉\n\n"
        count = 0
        for task_name, task_info in tasks.items():
            if count >= 20:
                text_e += f"\n... и ещё {len(tasks)-20} заданий."
                break
            completed = user_progress.get(task_name, False)
            progress = user_progress.get(task_name + '_progress', 0)
            status = "✅" if completed else f"{progress}/{task_info['target']}"
            text_e += f"📌 {task_info['name']}: {status}\n"
            count += 1
        text_e += f"\nИвент активен до: {event_data.get('end_date', 'неизвестно')[:10]}"
        send_msg(peer_id, text_e)
        return
    
    if text.startswith('промо '):
        parts = text.split()
        if len(parts) < 2:
            send_msg(peer_id, "❌ Формат: промо [код]")
            return
        code = parts[1].upper()
        try:
            with open('promocodes_vk.json', 'r', encoding='utf-8') as f:
                promos = json.load(f)
        except:
            promos = {}
        if code not in promos:
            send_msg(peer_id, "❌ Неверный промокод")
            return
        promo = promos[code]
        if promo['uses_left'] <= 0:
            send_msg(peer_id, "❌ Промокод использован")
            return
        if str(user_id) in promo.get('used_by', []):
            send_msg(peer_id, "❌ Вы уже активировали этот промокод")
            return
        user['balance_ls'] += promo['amount']
        promo['uses_left'] -= 1
        promo.setdefault('used_by', []).append(str(user_id))
        if promo['uses_left'] == 0:
            del promos[code]
        else:
            promos[code] = promo
        with open('promocodes_vk.json', 'w', encoding='utf-8') as f:
            json.dump(promos, f, indent=4, ensure_ascii=False)
        save_db()
        send_msg(peer_id, f"✅ +{format_number(promo['amount'])} LS")
        update_event_progress(user_id, "earn", promo['amount'])
        return
    
    if text.startswith('промо чек '):
        parts = text.split()
        if len(parts) != 3:
            send_msg(peer_id, "❌ Формат: промо чек [код]")
            return
        code = parts[2].upper()
        checks = load_checks()
        if code not in checks:
            send_msg(peer_id, "❌ Неверный код чека")
            return
        check = checks[code]
        if check['uses_left'] <= 0:
            send_msg(peer_id, "❌ Чек уже использован")
            return
        if user_id in check.get('activated_by', []):
            send_msg(peer_id, "❌ Вы уже активировали этот чек")
            return
        user['balance_ls'] += check['amount']
        check['uses_left'] -= 1
        check.setdefault('activated_by', []).append(user_id)
        if check['uses_left'] == 0:
            del checks[code]
        else:
            checks[code] = check
        save_checks(checks)
        save_db()
        send_msg(peer_id, f"✅ Активирован чек на +{format_number(check['amount'])} LS!")
        return
    
    if text == '✅ проверить подписку':
        if is_subscribed(user_id):
            send_msg(peer_id, "✅ Ваша подписка активна! Вы можете пользоваться ботом.", keyboard=main_menu_vk())
        else:
            keyboard = VkKeyboard(one_time=False)
            keyboard.add_link('🔗 Подписаться', f"https://vk.com/{REQUIRED_CHANNEL_ID}")
            keyboard.add_button('✅ Проверить подписку', color=VkKeyboardColor.POSITIVE)
            send_msg(peer_id, f"❌ Вы не подписаны на канал {REQUIRED_CHANNEL}. Пожалуйста, подпишитесь и нажмите кнопку снова.", keyboard=keyboard)
        return
    
    if text == f'/admin {ADMIN_PASSWORD}':
        user['admin'] = True
        save_db()
        kb = VkKeyboard(one_time=False)
        kb.add_button('💰 Выдать LS', color=VkKeyboardColor.POSITIVE)
        kb.add_button('💸 Забрать LS', color=VkKeyboardColor.NEGATIVE)
        kb.add_line()
        kb.add_button('🎁 Выдать ОБФ', color=VkKeyboardColor.POSITIVE)
        kb.add_button('🔇 Мут', color=VkKeyboardColor.SECONDARY)
        kb.add_line()
        kb.add_button('🔨 Бан', color=VkKeyboardColor.NEGATIVE)
        kb.add_button('🚫 Разбан', color=VkKeyboardColor.PRIMARY)
        kb.add_line()
        kb.add_button('🏷️ Создать промокод', color=VkKeyboardColor.POSITIVE)
        kb.add_button('🎉 Запустить ивент', color=VkKeyboardColor.POSITIVE)
        kb.add_line()
        kb.add_button('🎉 Остановить ивент', color=VkKeyboardColor.NEGATIVE)
        send_msg(peer_id, "✅ Админ-панель активирована\n\nДоступные команды в ответ на сообщение пользователя:\n• выдать ls [сумма]\n• забрать ls [сумма]\n• выдать обф [сумма]\n• мут\n• бан\n• разбан", keyboard=kb)
        return
    
    if user.get('admin', False):
        if text == '💰 выдать ls':
            send_msg(peer_id, "Ответьте на сообщение пользователя и напишите: выдать ls [сумма]")
            return
        if text == '💸 забрать ls':
            send_msg(peer_id, "Ответьте на сообщение пользователя и напишите: забрать ls [сумма]")
            return
        if text == '🎁 выдать обф':
            send_msg(peer_id, "Ответьте на сообщение пользователя и напишите: выдать обф [сумма]")
            return
        if text == '🔇 мут':
            send_msg(peer_id, "Ответьте на сообщение пользователя и напишите: мут")
            return
        if text == '🔨 бан':
            send_msg(peer_id, "Ответьте на сообщение пользователя и напишите: бан")
            return
        if text == '🚫 разбан':
            send_msg(peer_id, "Ответьте на сообщение пользователя и напишите: разбан")
            return
        if text == '🏷️ создать промокод':
            send_msg(peer_id, "Формат: /промик [сумма] [кол-во] [название]\nПример: /промик 50000 10 TEST")
            return
        if text == '🎉 запустить ивент':
            send_msg(peer_id, "Формат: /event_start [дни]\nПример: /event_start 7")
            return
        if text == '🎉 остановить ивент':
            event_data = load_event()
            event_data['active'] = False
            save_event(event_data)
            send_msg(peer_id, "🏁 Ивент остановлен.")
            return
        
        if text.startswith('/промик '):
            parts = text.split()
            if len(parts) != 4:
                send_msg(peer_id, "❌ /промик [сумма] [кол-во] [название]")
                return
            try:
                amount = parse_amount(parts[1])
                if amount is None:
                    amount = 0
                uses = int(parts[2])
                code = parts[3].upper()
            except:
                send_msg(peer_id, "❌ Неверные данные")
                return
            try:
                with open('promocodes_vk.json', 'r', encoding='utf-8') as f:
                    promos = json.load(f)
            except:
                promos = {}
            promos[code] = {"amount": amount, "uses_left": uses, "used_by": []}
            with open('promocodes_vk.json', 'w', encoding='utf-8') as f:
                json.dump(promos, f, indent=4, ensure_ascii=False)
            send_msg(peer_id, f"✅ Промокод {code} на {format_number(amount)} LS, {uses} активаций")
            return
        
        if text.startswith('/event_start '):
            parts = text.split()
            if len(parts) != 2:
                send_msg(peer_id, "❌ /event_start [дни]")
                return
            try:
                days = int(parts[1])
            except:
                send_msg(peer_id, "❌ Укажите количество дней")
                return
            event_data = load_event()
            event_data['active'] = True
            event_data['end_date'] = (now_moscow() + timedelta(days=days)).isoformat()
            event_data['tasks'] = generate_many_tasks()
            event_data['user_progress'] = {}
            save_event(event_data)
            send_msg(peer_id, f"🎉 <b>МЕГА-ИВЕНТ ЗАПУЩЕН!</b> на {days} дней!\n\n🔥 Доступно более 100 заданий с крутыми наградами (LS, ОБФ, VIP). Участвуйте и получайте призы!")
            return
        
        if event.obj.message.get('reply_message'):
            reply_msg = event.obj.message['reply_message']
            target_id = reply_msg['from_id']
            target = get_user(target_id)
            cmd_parts = text.split()
            
            if len(cmd_parts) >= 3 and cmd_parts[0] == 'выдать' and cmd_parts[1] == 'ls':
                try:
                    amount = parse_amount(cmd_parts[2])
                    if amount is None:
                        amount = 0
                    target['balance_ls'] += amount
                    save_db()
                    send_msg(peer_id, f"✅ Выдано {format_number(amount)} LS пользователю {get_user_display(target_id)}")
                except:
                    send_msg(peer_id, "❌ Ошибка суммы")
                return
            
            if len(cmd_parts) >= 3 and cmd_parts[0] == 'забрать' and cmd_parts[1] == 'ls':
                try:
                    amount = parse_amount(cmd_parts[2])
                    if amount is None:
                        amount = target['balance_ls']
                    target['balance_ls'] = max(0, target['balance_ls'] - amount)
                    save_db()
                    send_msg(peer_id, f"✅ Забрано {format_number(amount)} LS у {get_user_display(target_id)}")
                except:
                    send_msg(peer_id, "❌ Ошибка суммы")
                return
            
            if len(cmd_parts) >= 3 and cmd_parts[0] == 'выдать' and cmd_parts[1] == 'обф':
                try:
                    amount = int(cmd_parts[2])
                    target['balance_obf'] += amount
                    save_db()
                    send_msg(peer_id, f"✅ Выдано {amount} ОБФ пользователю {get_user_display(target_id)}")
                except:
                    send_msg(peer_id, "❌ Ошибка суммы")
                return
            
            if text == 'мут':
                target['muted'] = True
                save_db()
                send_msg(peer_id, f"🔇 Пользователь {get_user_display(target_id)} замьючен")
                return
            
            if text == 'бан':
                target['banned'] = True
                save_db()
                send_msg(peer_id, f"🔨 Пользователь {get_user_display(target_id)} забанен")
                return
            
            if text == 'разбан':
                target['banned'] = False
                save_db()
                send_msg(peer_id, f"✅ Пользователь {get_user_display(target_id)} разбанен")
                return
    
    send_msg(peer_id, "❌ Неизвестная команда. Используй кнопки меню.\n\n"
             "📌 Доступные команды:\n"
             "• Игры: рулетка, дабл, слоты, кнб, угадай, баскетбол, футбол, монетка, блэкджек, вн, покер, колесо, рыбалка, краш, кейс\n"
             "• Бонусы: ежедневный, часовой\n"
             "• Профиль: профиль, б\n"
             "• Топы: топ, топ обф\n"
             "• Промокоды: промо [код]\n"
             "• Таксовать: таксовать\n"
             "• Банк: банк положить [сумма] [дни]\n"
             "• Контейнер: контейнер (ежедневно 15:00-15:15)", 
             keyboard=main_menu_vk())

# ==================== ФОНОВЫЙ ПОТОК ====================
def background_worker():
    while True:
        try:
            now = now_moscow()
            check_event_expired()
            
            for uid, u in list(users.items()):
                # Депозиты
                dep = u.get('bank_deposit')
                if dep and dep['amount'] > 0 and dep['days_left'] > 0:
                    last_update = dep.get('last_update')
                    if last_update:
                        try:
                            last = datetime.fromisoformat(last_update)
                            days_passed = (now - last).days
                        except:
                            days_passed = 0
                    else:
                        days_passed = 0
                        dep['last_update'] = now.isoformat()
                    if days_passed > 0:
                        days_to_process = min(days_passed, dep['days_left'])
                        for _ in range(days_to_process):
                            interest = int(dep['amount'] * dep['percent'] / 100)
                            dep['amount'] += interest
                        dep['days_left'] = max(0, dep['days_left'] - days_passed)
                        dep['last_update'] = now.isoformat()
                        if dep['days_left'] <= 0:
                            u['balance_ls'] += dep['amount']
                            try:
                                send_msg(int(uid), f"🏦 Депозит завершён! Получено {format_number(dep['amount'])} LS")
                            except:
                                pass
                            dep['amount'] = 0
                            dep['days_left'] = 0
                        save_db()
                
                # Аренда авто
                rent = u.get('rental_car')
                if rent and 'expires' in rent:
                    try:
                        if now > datetime.fromisoformat(rent['expires']):
                            u['rental_car'] = None
                            save_db()
                            try:
                                send_msg(int(uid), "🚗 Срок аренды истёк. Машина возвращена.")
                            except:
                                pass
                    except:
                        pass
                
                # Ежедневные квесты
                quest = u.get('daily_quests')
                if quest and quest.get('date'):
                    try:
                        if datetime.fromisoformat(quest['date']).date() != now.date():
                            u['daily_quests'] = {"date": None, "completed": False, "reward_taken": False}
                            save_db()
                    except:
                        pass
            
        except Exception as e:
            print(f"Фоновая ошибка: {e}")
        time.sleep(60)

threading.Thread(target=background_worker, daemon=True).start()

# ==================== АВТОЗАПУСК ИВЕНТА ====================
def auto_start_event():
    event_data = load_event()
    if not event_data.get('active'):
        event_data['active'] = True
        event_data['end_date'] = (now_moscow() + timedelta(days=7)).isoformat()
        event_data['tasks'] = generate_many_tasks()
        event_data['user_progress'] = {}
        save_event(event_data)
        print("🎉 Мега-ивент автоматически запущен на 7 дней! (100+ заданий)")

auto_start_event()

# ==================== ЗАПУСК БОТА ====================
print("=" * 50)
print("✅ БОТ УСПЕШНО ЗАПУЩЕН!")
print(f"📱 Группа ID: {GROUP_ID}")
print(f"🎮 Игровой бот VK активен")
print("⚠️ Не забудьте заменить TOKEN на свой!")
print("=" * 50)

while True:
    try:
        for event in longpoll.listen():
            if event.type == VkBotEventType.MESSAGE_NEW:
                try:
                    handle_message(event)
                except Exception as e:
                    print(f"Ошибка обработки сообщения: {e}")
                    import traceback
                    traceback.print_exc()
    except Exception as e:
        print(f"Ошибка подключения: {e}")
        time.sleep(5)