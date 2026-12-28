from bot.application.announcements.announcement_audience import AnnouncementAudience
from bot.application.announcements.announcements import Announcements
from bot.application.announcements.announcer import Announcer
from bot.infrastructure.announcements.announcement_reading import SqlAnnouncementReader
from bot.infrastructure.announcements.audience_store import SqlAudienceStore
from bot.infrastructure.announcements.contact_cipher import ContactCipher
from bot.infrastructure.announcements.delivery_log import SqlDeliveryLog
from bot.infrastructure.announcements.delivery_queue import SqlDeliveryQueue
from bot.infrastructure.announcements.draft_store import SqlAttachmentStore, SqlDraftStore
from bot.infrastructure.announcements.run_store import SqlAnnouncementEnds, SqlAnnouncementStarts
from bot.infrastructure.announcements.subscriber_store import SqlSubscriberContacts
from bot.ports.storage.announcement_ports import AnnouncementStores, Deliveries
from bot.settings import Settings


def contact_cipher(settings: Settings) -> ContactCipher | None:
    return ContactCipher.from_keys(settings.contact_encryption_key, settings.contact_hash_key)


def announcement_service(settings: Settings) -> Announcements:
    cipher = contact_cipher(settings)
    contacts = SqlSubscriberContacts(cipher) if cipher else None
    stores = announcement_stores()
    return Announcements(
        stores,
        AnnouncementAudience(SqlAudienceStore(), contacts),
        Announcer(stores, Deliveries(SqlDeliveryQueue(contacts), SqlDeliveryLog())),
    )


def announcement_stores() -> AnnouncementStores:
    return AnnouncementStores(
        SqlAnnouncementReader(),
        SqlDraftStore(),
        SqlAttachmentStore(),
        SqlAnnouncementStarts(),
        SqlAnnouncementEnds(),
    )
