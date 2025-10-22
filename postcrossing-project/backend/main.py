
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from pymongo import MongoClient, ASCENDING, DESCENDING
from bson import ObjectId
from passlib.context import CryptContext
from jose import JWTError, jwt
from datetime import datetime, timedelta, timezone
from typing import Optional, List
from pydantic import BaseModel, EmailStr, Field
import os
from dotenv import load_dotenv
import random

load_dotenv()


MONGO_URI = os.getenv('MONGO_URI', 'mongodb://localhost:27017/')
DB_NAME = 'postcrossing'
JWT_SECRET = os.getenv('JWT_SECRET', 'your-secret-key-change-in-production')
JWT_ALGORITHM = 'HS256'
JWT_EXPIRATION_DAYS = 7

app = FastAPI(title="PostCrossing API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

client = MongoClient(MONGO_URI)
db = client[DB_NAME]

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer()

def objectid_str(obj):
    if isinstance(obj, ObjectId):
        return str(obj)
    return obj


class Address(BaseModel):
    street: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: str
    postalCode: Optional[str] = None
    countryCode: Optional[str] = None


class Profile(BaseModel):
    firstName: Optional[str] = None
    lastName: Optional[str] = None
    bio: Optional[str] = None
    avatar: Optional[str] = None
    dateOfBirth: Optional[datetime] = None


class Preferences(BaseModel):
    categories: List[str] = []
    languages: List[str] = ["English"]
    allowDuplicates: bool = False


class RegisterRequest(BaseModel):
    username: str
    email: EmailStr
    password: str
    address: Address
    profile: Optional[Profile] = None


class LoginRequest(BaseModel):
    username: str
    password: str


class UpdateProfileRequest(BaseModel):
    profile: Optional[Profile] = None
    preferences: Optional[Preferences] = None


class PostcardSentRequest(BaseModel):
    message: Optional[str] = ""
    imageUrl: Optional[str] = None
    tags: List[str] = []


class FavoriteRequest(BaseModel):
    postcardId: str
    notes: Optional[str] = ""


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(days=JWT_EXPIRATION_DAYS)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, JWT_SECRET, algorithm=JWT_ALGORITHM)


async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    try:
        token = credentials.credentials
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id = payload.get("userId")
        username = payload.get("username")

        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid token")

        return {"userId": ObjectId(user_id), "username": username}
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")


def generate_postcard_id(country_code: str) -> str:
    """Generate unique postcard ID for a country"""
    last_postcard = db.postcards.find_one(
        {"postcardId": {"$regex": f"^{country_code}-"}},
        sort=[("postcardId", DESCENDING)]
    )

    number = 1
    if last_postcard:
        try:
            last_number = int(last_postcard["postcardId"].split("-")[1])
            number = last_number + 1
        except:
            number = 1

    return f"{country_code}-{number}"


@app.post("/api/auth/register", status_code=201)
async def register(data: RegisterRequest):
    # Check if user exists
    existing = db.users.find_one({"$or": [
        {"username": data.username},
        {"email": data.email}
    ]})

    if existing:
        raise HTTPException(status_code=400, detail="Username or email already exists")

    # Get country code
    country = db.countries.find_one({"name": data.address.country})
    country_code = country["code"] if country else data.address.country[:2].upper()

    # Create user
    user = {
        "username": data.username,
        "email": data.email,
        "password": hash_password(data.password),
        "profile": data.profile.dict() if data.profile else {},
        "address": {**data.address.dict(), "countryCode": country_code},
        "preferences": {
            "categories": [],
            "languages": ["English"],
            "allowDuplicates": False
        },
        "statistics": {
            "sent": 0,
            "received": 0,
            "traveling": 0,
            "registered": datetime.now(timezone.utc),
            "lastActive": datetime.now(timezone.utc)
        },
        "status": "active",
        "slots": {
            "total": 5,
            "available": 5
        },
        "createdAt": datetime.now(timezone.utc),
        "updatedAt": datetime.now(timezone.utc)
    }

    result = db.users.insert_one(user)

    # Create token
    token = create_access_token({
        "userId": str(result.inserted_id),
        "username": data.username
    })

    return {
        "message": "User registered successfully",
        "token": token,
        "user": {
            "id": str(result.inserted_id),
            "username": data.username,
            "email": data.email
        }
    }


@app.post("/api/auth/login")
async def login(data: LoginRequest):
    user = db.users.find_one({"username": data.username})

    if not user or not verify_password(data.password, user["password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    # Update last active
    db.users.update_one(
        {"_id": user["_id"]},
        {"$set": {"statistics.lastActive": datetime.now(timezone.utc)}}
    )

    token = create_access_token({
        "userId": str(user["_id"]),
        "username": user["username"]
    })

    return {
        "token": token,
        "user": {
            "id": str(user["_id"]),
            "username": user["username"],
            "email": user["email"],
            "country": user["address"]["country"]
        }
    }


@app.get("/api/users/me")
async def get_profile(current_user: dict = Depends(get_current_user)):
    user = db.users.find_one({"_id": current_user["userId"]}, {"password": 0})

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user["_id"] = str(user["_id"])
    return user


@app.put("/api/users/me")
async def update_profile(
        data: UpdateProfileRequest,
        current_user: dict = Depends(get_current_user)
):
    update = {"$set": {"updatedAt": datetime.now(timezone.utc)}}

    if data.profile:
        update["$set"]["profile"] = data.profile.dict(exclude_none=True)
    if data.preferences:
        update["$set"]["preferences"] = data.preferences.dict()

    db.users.update_one({"_id": current_user["userId"]}, update)

    return {"message": "Profile updated successfully"}


@app.get("/api/users/{username}/stats")
async def get_user_stats(username: str):
    user = db.users.find_one(
        {"username": username},
        {"statistics": 1, "username": 1, "address": 1}
    )

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    return {
        "username": user["username"],
        "country": user["address"]["country"],
        "statistics": user["statistics"]
    }



@app.post("/api/postcards/request")
async def request_postcard(current_user: dict = Depends(get_current_user)):
    """Request to send a postcard with RECIPROCAL MATCHING"""

    # --- FIX: validate current_user and user record ---
    if not current_user or "userId" not in current_user:
        raise HTTPException(status_code=401, detail="Invalid authentication token")

    user = db.users.find_one({"_id": current_user["userId"]})
    if not user:
        raise HTTPException(status_code=404, detail="User not found or deleted")

    # RECIPROCAL MATCHING: Find someone from queue who needs a match
    match = db.postcardQueue.find_one(
        {
            "country": {"$ne": user["address"]["country"]},
            "userId": {"$ne": current_user["userId"]},
            "isWaitingForMatch": True  # Only match with those waiting
        },
        sort=[("priority", DESCENDING), ("lastMatchedAt", ASCENDING)]
    )

    receiver = None
    is_reciprocal = False
    reciprocal_postcard_id = None

    if match:
        is_reciprocal = True
        receiver = db.users.find_one({"_id": match["userId"]})


        if receiver and receiver["slots"]["available"] > 0:
            print(f"RECIPROCAL MATCH: {user['username']} ↔ {receiver['username']}")

            db.postcardQueue.update_one(
                {"_id": match["_id"]},
                {"$set": {"isWaitingForMatch": False}}
            )
        else:
            db.postcardQueue.delete_one({"_id": match["_id"]})
            receiver = None
            is_reciprocal = False

    if not receiver:
        print(f" No reciprocal match found, assigning random user to {user['username']}")
        users = list(db.users.find({
            "address.country": {"$ne": user["address"]["country"]},
            "_id": {"$ne": current_user["userId"]},
            "status": "active",
            "slots.available": {"$gt": 0}
        }))

        if not users:
            raise HTTPException(
                status_code=400,
                detail="No available users from other countries"
            )

        receiver = random.choice(users)
        is_reciprocal = False


    postcard_id = generate_postcard_id(user["address"]["countryCode"])

    postcard = {
        "postcardId": postcard_id,
        "sender": {
            "userId": user["_id"],
            "username": user["username"],
            "country": user["address"]["country"]
        },
        "receiver": {
            "userId": receiver["_id"],
            "username": receiver["username"],
            "country": receiver["address"]["country"],
            "address": receiver["address"]
        },
        "status": "requested",
        "message": "",
        "imageUrl": None,
        "tags": [],
        "dates": {
            "requested": datetime.now(timezone.utc),
            "sent": None,
            "received": None
        },
        "travelTime": None,
        "distance": None,
        "isReciprocal": is_reciprocal,
        "reciprocalFor": None,
        "createdAt": datetime.now(timezone.utc),
        "updatedAt": datetime.now(timezone.utc)
    }

    postcard_result = db.postcards.insert_one(postcard)

    if is_reciprocal:
        reciprocal_postcard_id = generate_postcard_id(receiver["address"]["countryCode"])

        reciprocal_postcard = {
            "postcardId": reciprocal_postcard_id,
            "sender": {
                "userId": receiver["_id"],
                "username": receiver["username"],
                "country": receiver["address"]["country"]
            },
            "receiver": {
                "userId": user["_id"],
                "username": user["username"],
                "country": user["address"]["country"],
                "address": user["address"]
            },
            "status": "requested",
            "message": "",
            "imageUrl": None,
            "tags": [],
            "dates": {
                "requested": datetime.now(timezone.utc),
                "sent": None,
                "received": None
            },
            "travelTime": None,
            "distance": None,
            "isReciprocal": True,
            "reciprocalFor": postcard_result.inserted_id,
            "createdAt": datetime.now(timezone.utc),
            "updatedAt": datetime.now(timezone.utc)
        }

        reciprocal_result = db.postcards.insert_one(reciprocal_postcard)

        db.postcards.update_one(
            {"_id": postcard_result.inserted_id},
            {"$set": {"reciprocalFor": reciprocal_result.inserted_id}}
        )

        # Decrease slot for receiver too
        db.users.update_one(
            {"_id": receiver["_id"]},
            {
                "$inc": {
                    "slots.available": -1,
                    "statistics.traveling": 1
                }
            }
        )

        db.notifications.insert_one({
            "userId": receiver["_id"],
            "type": "reciprocal_match",
            "title": "Reciprocal Match Found!",
            "message": f"You've been matched with {user['username']} from {user['address']['country']}! Send your postcard with ID: {reciprocal_postcard_id}",
            "relatedId": reciprocal_result.inserted_id,
            "isRead": False,
            "createdAt": datetime.now(timezone.utc)
        })
    else:
        db.postcardQueue.update_one(
            {"userId": current_user["userId"]},
            {
                "$set": {
                    "username": user["username"],
                    "country": user["address"]["country"],
                    "countryCode": user["address"]["countryCode"],
                    "preferences": user["preferences"],
                    "lastMatchedAt": datetime.now(timezone.utc),
                    "priority": 0,
                    "isWaitingForMatch": True,
                    "updatedAt": datetime.now(timezone.utc)
                },
                "$push": {
                    "pendingPostcards": {
                        "postcardId": postcard_result.inserted_id,
                        "requestedAt": datetime.now(timezone.utc)
                    }
                },
                "$setOnInsert": {
                    "createdAt": datetime.now(timezone.utc)
                }
            },
            upsert=True
        )
    db.users.update_one(
        {"_id": current_user["userId"]},
        {
            "$inc": {
                "slots.available": -1,
                "statistics.traveling": 1
            }
        }
    )

    response = {
        "message": "Postcard request created" + (" - RECIPROCAL MATCH!" if is_reciprocal else ""),
        "postcard": {
            "postcardId": postcard_id,
            "receiver": {
                "username": receiver["username"],
                "address": receiver["address"]
            },
            "isReciprocal": is_reciprocal
        }
    }

    if is_reciprocal:
        response["reciprocalPostcard"] = {
            "postcardId": reciprocal_postcard_id,
            "sender": receiver["username"],
            "receiver": user["username"],
            "message": f"Reciprocal postcard created! {receiver['username']} will send you a card too!"
        }

    return response


@app.put("/api/postcards/{postcard_id}/sent")
async def mark_sent(
        postcard_id: str,
        data: PostcardSentRequest,
        current_user: dict = Depends(get_current_user)
):
    postcard = db.postcards.find_one({"postcardId": postcard_id})

    if not postcard:
        raise HTTPException(status_code=404, detail="Postcard not found")

    if postcard["sender"]["userId"] != current_user["userId"]:
        raise HTTPException(status_code=403, detail="Not authorized")

    if postcard["status"] != "requested":
        raise HTTPException(status_code=400, detail="Postcard already marked as sent")

    db.postcards.update_one(
        {"postcardId": postcard_id},
        {
            "$set": {
                "status": "traveling",
                "message": data.message,
                "imageUrl": data.imageUrl,
                "tags": data.tags,
                "dates.sent": datetime.now(timezone.utc),
                "updatedAt": datetime.now(timezone.utc)
            }
        }
    )

    db.users.update_one(
        {"_id": current_user["userId"]},
        {"$inc": {"statistics.sent": 1}}
    )

    db.notifications.insert_one({
        "userId": postcard["receiver"]["userId"],
        "type": "postcard_sent",
        "title": "Postcard on the way!",
        "message": f"{postcard['sender']['username']} has sent you a postcard! ({postcard_id})",
        "relatedId": postcard["_id"],
        "isRead": False,
        "createdAt": datetime.now(timezone.utc)
    })

    return {"message": "Postcard marked as sent"}


@app.put("/api/postcards/{postcard_id}/received")
async def mark_received(
        postcard_id: str,
        current_user: dict = Depends(get_current_user)
):
    postcard = db.postcards.find_one({"postcardId": postcard_id})

    if not postcard:
        raise HTTPException(status_code=404, detail="Postcard not found")

    if postcard["receiver"]["userId"] != current_user["userId"]:
        raise HTTPException(status_code=403, detail="Not authorized")

    if postcard["status"] == "received":
        raise HTTPException(status_code=400, detail="Postcard already registered")

    received_date = datetime.now(timezone.utc)
    travel_time = (received_date - postcard["dates"]["sent"]).days if postcard["dates"]["sent"] else 0

    db.postcards.update_one(
        {"postcardId": postcard_id},
        {
            "$set": {
                "status": "received",
                "dates.received": received_date,
                "travelTime": travel_time,
                "updatedAt": received_date
            }
        }
    )

    db.users.update_one(
        {"_id": postcard["sender"]["userId"]},
        {
            "$inc": {
                "slots.available": 1,
                "statistics.traveling": -1
            }
        }
    )

    db.users.update_one(
        {"_id": current_user["userId"]},
        {"$inc": {"statistics.received": 1}}
    )

    db.postcardQueue.update_one(
        {"userId": postcard["sender"]["userId"]},
        {"$pull": {"pendingPostcards": {"postcardId": postcard["_id"]}}}
    )

    db.notifications.insert_one({
        "userId": postcard["sender"]["userId"],
        "type": "postcard_received",
        "title": "Your postcard arrived!",
        "message": f"{postcard['receiver']['username']} received your postcard! ({travel_time} days)",
        "relatedId": postcard["_id"],
        "isRead": False,
        "createdAt": datetime.now(timezone.utc)
    })

    return {
        "message": "Postcard registered successfully",
        "travelTime": travel_time
    }


@app.get("/api/postcards/{postcard_id}")
async def get_postcard(postcard_id: str):
    postcard = db.postcards.find_one({"postcardId": postcard_id})

    if not postcard:
        raise HTTPException(status_code=404, detail="Postcard not found")

    postcard["_id"] = str(postcard["_id"])
    postcard["sender"]["userId"] = str(postcard["sender"]["userId"])
    postcard["receiver"]["userId"] = str(postcard["receiver"]["userId"])
    if postcard.get("reciprocalFor"):
        postcard["reciprocalFor"] = str(postcard["reciprocalFor"])

    return postcard


@app.get("/api/postcards/sent")
async def get_sent_postcards(current_user: dict = Depends(get_current_user)):


    if not current_user or "userId" not in current_user:
        raise HTTPException(status_code=401, detail="Invalid authentication token")

    query = {"senderId": current_user["userId"]}
    postcards = list(db.postcards.find(query))


    if not postcards:
        return {
            "postcards": [],
            "message": "No sent postcards found yet. Start sending some to receive more!",
            "count": 0
        }

    return {
        "postcards": postcards,
        "message": f"Found {len(postcards)} sent postcards.",
        "count": len(postcards)
    }


@app.get("/api/postcards/received")
async def get_received_postcards(
        page: int = 1,
        limit: int = 20,
        current_user: dict = Depends(get_current_user)
):
    query = {"receiver.userId": current_user["userId"], "status": "received"}

    total = db.postcards.count_documents(query)
    postcards = list(db.postcards.find(query)
                     .sort("dates.received", DESCENDING)
                     .skip((page - 1) * limit)
                     .limit(limit))

    for p in postcards:
        p["_id"] = str(p["_id"])
        p["sender"]["userId"] = str(p["sender"]["userId"])
        p["receiver"]["userId"] = str(p["receiver"]["userId"])
        if p.get("reciprocalFor"):
            p["reciprocalFor"] = str(p["reciprocalFor"])

    return {
        "postcards": postcards,
        "pagination": {
            "page": page,
            "limit": limit,
            "total": total,
            "pages": (total + limit - 1) // limit
        }
    }


@app.get("/api/postcards/traveling")
async def get_traveling_postcards(current_user: dict = Depends(get_current_user)):
    postcards = list(db.postcards.find({
        "sender.userId": current_user["userId"],
        "status": {"$in": ["requested", "traveling"]}
    }).sort("dates.sent", DESCENDING))

    for p in postcards:
        p["_id"] = str(p["_id"])
        p["sender"]["userId"] = str(p["sender"]["userId"])
        p["receiver"]["userId"] = str(p["receiver"]["userId"])
        if p.get("reciprocalFor"):
            p["reciprocalFor"] = str(p["reciprocalFor"])

    return {"postcards": postcards}

@app.post("/api/favorites")
async def add_favorite(
        data: FavoriteRequest,
        current_user: dict = Depends(get_current_user)
):
    postcard = db.postcards.find_one({"postcardId": data.postcardId})
    if not postcard:
        raise HTTPException(status_code=404, detail="Postcard not found")

    try:
        db.favorites.insert_one({
            "userId": current_user["userId"],
            "postcardId": postcard["_id"],
            "notes": data.notes,
            "createdAt": datetime.now(timezone.utc)
        })
        return {"message": "Added to favorites"}
    except:
        raise HTTPException(status_code=400, detail="Already in favorites")


@app.get("/api/favorites")
async def get_favorites(current_user: dict = Depends(get_current_user)):
    favorites = list(db.favorites.aggregate([
        {"$match": {"userId": current_user["userId"]}},
        {
            "$lookup": {
                "from": "postcards",
                "localField": "postcardId",
                "foreignField": "_id",
                "as": "postcard"
            }
        },
        {"$unwind": "$postcard"},
        {"$sort": {"createdAt": -1}}
    ]))

    for f in favorites:
        f["_id"] = str(f["_id"])
        f["userId"] = str(f["userId"])
        f["postcardId"] = str(f["postcardId"])

    return {"favorites": favorites}


@app.delete("/api/favorites/{postcard_id}")
async def remove_favorite(
        postcard_id: str,
        current_user: dict = Depends(get_current_user)
):
    postcard = db.postcards.find_one({"postcardId": postcard_id})
    if not postcard:
        raise HTTPException(status_code=404, detail="Postcard not found")

    db.favorites.delete_one({
        "userId": current_user["userId"],
        "postcardId": postcard["_id"]
    })

    return {"message": "Removed from favorites"}

@app.get("/api/stats/global")
async def get_global_stats():
    total_users = db.users.count_documents({"status": "active"})
    total_postcards = db.postcards.count_documents({})
    traveling = db.postcards.count_documents({"status": {"$in": ["requested", "traveling"]}})
    reciprocal_matches = db.postcards.count_documents({"isReciprocal": True})

    countries = list(db.postcards.aggregate([
        {
            "$group": {
                "_id": "$sender.country",
                "count": {"$sum": 1}
            }
        },
        {"$sort": {"count": -1}},
        {"$limit": 10}
    ]))

    return {
        "totalUsers": total_users,
        "totalPostcards": total_postcards,
        "travelingPostcards": traveling,
        "reciprocalMatches": reciprocal_matches,
        "topCountries": countries
    }


@app.get("/api/countries")
async def get_countries():
    countries = list(db.countries.find().sort("name", ASCENDING))

    for c in countries:
        c["_id"] = str(c["_id"])

    return {"countries": countries}


@app.get("/api/notifications")
async def get_notifications(current_user: dict = Depends(get_current_user)):
    notifications = list(db.notifications.find({"userId": current_user["userId"]})
                         .sort("createdAt", DESCENDING)
                         .limit(50))

    for n in notifications:
        n["_id"] = str(n["_id"])
        n["userId"] = str(n["userId"])
        if "relatedId" in n:
            n["relatedId"] = str(n["relatedId"])

    return {"notifications": notifications}


@app.put("/api/notifications/{notification_id}/read")
async def mark_notification_read(
        notification_id: str,
        current_user: dict = Depends(get_current_user)
):
    db.notifications.update_one(
        {"_id": ObjectId(notification_id), "userId": current_user["userId"]},
        {"$set": {"isRead": True}}
    )

    return {"message": "Notification marked as read"}


@app.get("/api/queue/status")
async def get_queue_status(current_user: dict = Depends(get_current_user)):
    """Check if user is in queue waiting for reciprocal match"""
    queue_entry = db.postcardQueue.find_one({"userId": current_user["userId"]})

    if not queue_entry:

        return {
            "inQueue": False,
            "message": "You are not in the queue"
        }

    return {
        "inQueue": True,
        "waitingSince": queue_entry["lastMatchedAt"],
        "priority": queue_entry["priority"],
        "pendingPostcards": len(queue_entry.get("pendingPostcards", []))
    }

@app.get("/")
async def root():
    return {
        "message": "PostCrossing API with Reciprocal Matching",
        "version": "1.0.0",
        "docs": "/docs",
        "features": [
            " User Authentication (JWT)",
            " Reciprocal Postcard Matching",
            " Queue-based Fair Distribution",
            " Slot Management System",
            " Real-time Notifications",
            " Statistics Tracking"
        ]
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)