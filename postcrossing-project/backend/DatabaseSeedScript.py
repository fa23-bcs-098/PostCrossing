# seed.py - MongoDB Seed Script for PostCrossing
# Run with: python seed.py

from pymongo import MongoClient, ASCENDING, DESCENDING
from passlib.context import CryptContext
from datetime import datetime, timedelta, UTC
import random
from bson import ObjectId

MONGO_URI = 'mongodb://localhost:27017/'
DB_NAME = 'postcrossing'

# Initialize password context
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

countries = [
    {'code': 'US', 'name': 'United States'},
    {'code': 'CN', 'name': 'China'},
    {'code': 'DE', 'name': 'Germany'},
    {'code': 'JP', 'name': 'Japan'},
    {'code': 'UK', 'name': 'United Kingdom'},
    {'code': 'FR', 'name': 'France'},
    {'code': 'BR', 'name': 'Brazil'},
    {'code': 'CL', 'name': 'Chile'},
    {'code': 'IN', 'name': 'India'},
    {'code': 'AU', 'name': 'Australia'}
]


def hash_password(password: str) -> str:
    """Hash a password safely with bcrypt length limit"""
    # Bcrypt has a 72-byte limit, truncate if necessary
    if len(password.encode('utf-8')) > 72:
        password = password[:72]
    return pwd_context.hash(password)


def seed_database():
    client = MongoClient(MONGO_URI)

    try:
        # Connect to database
        db = client[DB_NAME]
        print('Connected to MongoDB')

        # Drop existing collections
        db.drop_collection('users')
        db.drop_collection('postcards')
        db.drop_collection('postcardQueue')
        db.drop_collection('countries')
        db.drop_collection('favorites')
        db.drop_collection('messages')
        db.drop_collection('notifications')
        print('Database cleared')

        # Get collections
        users_col = db['users']
        postcards_col = db['postcards']
        queue_col = db['postcardQueue']
        countries_col = db['countries']
        favorites_col = db['favorites']

        # Seed Countries
        countries_data = []
        for c in countries:
            countries_data.append({
                **c,
                'postcardsSent': 0,
                'postcardsReceived': 0,
                'activeUsers': 0,
                'flag': f"https://flagcdn.com/w40/{c['code'].lower()}.png"
            })

        countries_col.insert_many(countries_data)
        print('Countries seeded')

        # Seed Users
        users = []
        usernames = [
            'john_usa', 'mei_china', 'hans_germany', 'yuki_japan', 'emma_uk',
            'pierre_france', 'carlos_brazil', 'sofia_chile', 'raj_india', 'olivia_australia',
            'mike_usa', 'li_china', 'anna_germany', 'kenji_japan', 'lucy_uk'
        ]

        # Hash password once for all users
        hashed_password = hash_password('password123')

        for i, username in enumerate(usernames):
            country = countries[i % len(countries)]

            users.append({
                'username': username,
                'email': f'{username}@example.com',
                'password': hashed_password,
                'profile': {
                    'firstName': username.split('_')[0].capitalize(),
                    'lastName': 'Doe',
                    'bio': f"Hello! I love postcards from {country['name']}!",
                    'avatar': f"https://i.pravatar.cc/150?u={username}",
                    'dateOfBirth': datetime(1990, 1, 1)
                },
                'address': {
                    'street': f'{100 + i} Main Street',
                    'city': 'New York' if country['name'] == 'United States' else country['name'].split()[0],
                    'state': 'State',
                    'country': country['name'],
                    'postalCode': f'{10000 + i}',
                    'countryCode': country['code']
                },
                'preferences': {
                    'categories': ['nature', 'cities', 'animals'],
                    'languages': ['English'],
                    'allowDuplicates': False
                },
                'statistics': {
                    'sent': random.randint(0, 50),
                    'received': random.randint(0, 50),
                    'traveling': random.randint(0, 5),
                    'registered': datetime(2024, 1, 1),
                    'lastActive': datetime.now(UTC)
                },
                'status': 'active',
                'slots': {
                    'total': 5,
                    'available': random.randint(1, 5)
                },
                'createdAt': datetime.now(UTC),
                'updatedAt': datetime.now(UTC)
            })

        inserted_users = users_col.insert_many(users)
        user_ids = list(inserted_users.inserted_ids)
        print(f'{len(users)} users seeded')

        # Seed Postcards
        postcards = []
        postcard_counter = {
            'US': 11797800,
            'CN': 4087990,
            'CL': 34260,
            'DE': 500000,
            'JP': 300000
        }

        for i in range(30):
            sender_idx = random.randint(0, len(users) - 1)
            receiver_idx = random.randint(0, len(users) - 1)

            # Ensure sender and receiver are different
            while receiver_idx == sender_idx:
                receiver_idx = random.randint(0, len(users) - 1)

            sender = users[sender_idx]
            receiver = users[receiver_idx]

            country_code = sender['address']['countryCode']
            if country_code not in postcard_counter:
                postcard_counter[country_code] = random.randint(100000, 1000000)
            postcard_counter[country_code] += 1

            status_options = ['sent', 'traveling', 'received']
            status = random.choice(status_options)

            requested_date = datetime(2024, 10, random.randint(1, 20))
            sent_date = requested_date + timedelta(days=1)
            received_date = sent_date + timedelta(days=random.randint(5, 25)) if status == 'received' else None

            postcards.append({
                'postcardId': f"{country_code}-{postcard_counter[country_code]}",
                'sender': {
                    'userId': user_ids[sender_idx],
                    'username': sender['username'],
                    'country': sender['address']['country']
                },
                'receiver': {
                    'userId': user_ids[receiver_idx],
                    'username': receiver['username'],
                    'country': receiver['address']['country'],
                    'address': receiver['address']
                },
                'status': status,
                'message': f"Hello from {sender['address']['country']}! Hope you enjoy this postcard.",
                'imageUrl': f"https://picsum.photos/600/400?random={i}",
                'tags': ['nature', 'landscape'],
                'dates': {
                    'requested': requested_date,
                    'sent': sent_date,
                    'received': received_date
                },
                'travelTime': (received_date - sent_date).days if received_date else None,
                'distance': random.randint(100, 10000),
                'isReciprocal': False,
                'reciprocalFor': None,
                'createdAt': requested_date,
                'updatedAt': received_date or sent_date
            })

        inserted_postcards = postcards_col.insert_many(postcards)
        print(f'{len(postcards)} postcards seeded')

        # Seed Queue
        queue_entries = []
        for i in range(5):
            user = users[i]
            queue_entries.append({
                'userId': user_ids[i],
                'username': user['username'],
                'country': user['address']['country'],
                'countryCode': user['address']['countryCode'],
                'preferences': user['preferences'],
                'pendingPostcards': [],
                'lastMatchedAt': datetime(2024, 10, random.randint(1, 20)),
                'priority': random.randint(0, 100),
                'createdAt': datetime.now(UTC),
                'updatedAt': datetime.now(UTC)
            })

        queue_col.insert_many(queue_entries)
        print(f'{len(queue_entries)} queue entries seeded')

        # Seed Favorites
        favorites = []
        for i in range(10):
            user_idx = random.randint(0, len(users) - 1)
            postcard_idx = random.randint(0, len(postcards) - 1)

            favorites.append({
                'userId': user_ids[user_idx],
                'postcardId': list(inserted_postcards.inserted_ids)[postcard_idx],
                'notes': 'Beautiful postcard!',
                'createdAt': datetime.now(UTC)
            })

        favorites_col.insert_many(favorites)
        print(f'{len(favorites)} favorites seeded')

        # Create Indexes
        users_col.create_index([('username', ASCENDING)], unique=True)
        users_col.create_index([('email', ASCENDING)], unique=True)
        users_col.create_index([('address.country', ASCENDING)])
        users_col.create_index([('status', ASCENDING)])

        postcards_col.create_index([('postcardId', ASCENDING)], unique=True)
        postcards_col.create_index([('sender.userId', ASCENDING)])
        postcards_col.create_index([('receiver.userId', ASCENDING)])
        postcards_col.create_index([('status', ASCENDING)])
        postcards_col.create_index([('sender.userId', ASCENDING), ('status', ASCENDING)])
        postcards_col.create_index([('receiver.userId', ASCENDING), ('status', ASCENDING)])

        queue_col.create_index([('userId', ASCENDING)], unique=True)
        queue_col.create_index([('country', ASCENDING)])
        queue_col.create_index([('priority', DESCENDING)])

        countries_col.create_index([('code', ASCENDING)], unique=True)

        favorites_col.create_index([('userId', ASCENDING), ('postcardId', ASCENDING)], unique=True)

        print('Indexes created')

        print('\n Database seeding completed successfully!')
        print('\nSample data:')
        print(f'- Users: {len(users)}')
        print(f'- Postcards: {len(postcards)}')
        print(f'- Queue entries: {len(queue_entries)}')
        print(f'- Countries: {len(countries)}')
        print('\nTest credentials:')
        print('Username: john_usa')
        print('Password: password123')

    except Exception as error:
        print(f'Error seeding database: {error}')
        import traceback
        traceback.print_exc()
    finally:
        client.close()


if __name__ == '__main__':
    seed_database()