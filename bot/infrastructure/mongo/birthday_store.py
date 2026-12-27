from collections import defaultdict
from datetime import date
from typing import ClassVar

from pymongo import UpdateOne

from bot.domain.models.chats.birthday import Birthday, dates_celebrated
from bot.domain.shared.jid import normalize_jid, normalize_jids
from bot.infrastructure.mongo.mongodb import MongoDBConnection


class BirthdayBook:
    """Writes each chat's birthdays and the text its members get on the day."""

    BIRTHDAYS: ClassVar[str] = 'birthdays'
    MESSAGES: ClassVar[str] = 'birthday_messages'

    async def register(self, chat_jid: str, birthdays: list[Birthday]) -> None:
        # The id pins one date per person per chat, so registering again replaces it.
        updates = [
            UpdateOne(
                {'_id': f'{chat_jid}:{normalize_jid(birthday.user_jid)}'},
                {
                    '$set': {
                        'chat_jid': chat_jid,
                        'user_jid': normalize_jid(birthday.user_jid),
                        'day': birthday.day,
                        'month': birthday.month,
                    }
                },
                upsert=True,
            )
            for birthday in birthdays
        ]
        await MongoDBConnection.collection(self.BIRTHDAYS).bulk_write(updates)

    async def remove(self, chat_jid: str, user_jids: list[str]) -> int:
        result = await MongoDBConnection.collection(self.BIRTHDAYS).delete_many(
            {'chat_jid': chat_jid, 'user_jid': {'$in': normalize_jids(user_jids)}}
        )
        return result.deleted_count

    async def save_message(self, chat_jid: str, text: str) -> None:
        await MongoDBConnection.collection(self.MESSAGES).update_one(
            {'_id': chat_jid}, {'$set': {'text': text}}, upsert=True
        )


class BirthdayCalendar:
    """Reads what BirthdayBook wrote: who celebrates when, and with which text."""

    async def of_chat(self, chat_jid: str) -> list[Birthday]:
        cursor = MongoDBConnection.collection(BirthdayBook.BIRTHDAYS).find({'chat_jid': chat_jid})
        return [self._to_birthday(document) async for document in cursor]

    async def on(self, today: date) -> dict[str, list[str]]:
        dates = [{'day': day, 'month': month} for day, month in dates_celebrated(today)]
        cursor = MongoDBConnection.collection(BirthdayBook.BIRTHDAYS).find({'$or': dates})
        celebrants: defaultdict[str, list[str]] = defaultdict(list)
        async for document in cursor:
            celebrants[document['chat_jid']].append(document['user_jid'])
        return dict(celebrants)

    async def message_for(self, chat_jid: str) -> str | None:
        document = await MongoDBConnection.collection(BirthdayBook.MESSAGES).find_one(
            {'_id': chat_jid}
        )
        return document['text'] if document else None

    @staticmethod
    def _to_birthday(document: dict) -> Birthday:
        return Birthday(document['user_jid'], day=document['day'], month=document['month'])
