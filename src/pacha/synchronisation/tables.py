"""The tables of the SQLite file that only Synchronisation and membership writes (D-1057).

The file holds one table per entity class of the module's class diagrams, a column per
attribute, and each link as the diagrams' notes say; the rules are those of
tools/module_tables/rules.py. tools/module_tables writes this file from the class
diagrams, so a change goes into the design, and the command runs again.
"""

# pylint: disable=duplicate-code  # One generator writes the tables of every module.
# pylint: disable=too-many-lines  # The generator writes every table of the module here.

from pathlib import Path
from typing import Final

from pacha.shared_kernel.files import Module, OwnFile, Tables, own_file_path
from pacha.shared_kernel.own_lock import open_file

TABLES: Final = Tables(
    module=Module.SYNCHRONISATION,
    statements=(
        (
            'CREATE TABLE "access_to_withdraw" (\n'
            "  -- PersonId: whom an act deleted or anonymised\n"
            '  "person" TEXT NOT NULL PRIMARY KEY,\n'
            '  "account" TEXT NOT NULL -- StorageAccountId: the contact that the act erased\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "blanked_record" (\n'
            '  "line" TEXT NOT NULL, -- Fingerprint: the line as its author signed it\n'
            '  "file" TEXT NOT NULL, -- Fingerprint: the file that holds the record blanked\n'
            '  PRIMARY KEY ("line", "file")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "blanking" (\n'
            '  "act" TEXT NOT NULL, -- RecordId: the act that takes the body\n'
            '  "target" TEXT NOT NULL, -- RecordId: the record that the act names\n'
            '  PRIMARY KEY ("act", "target")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "blanking_act" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the BlankingAct\n'
            '  "person" TEXT NOT NULL -- PersonId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "brought_file" (\n'
            '  "file" TEXT NOT NULL PRIMARY KEY, -- Fingerprint: the accepted file\n'
            '  "exchange" TEXT NOT NULL -- the row of exchange_log that brought it\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "bundle" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Bundle\n'
            '  "folder" TEXT NOT NULL, -- SharedFolder\n'
            '  "hash" TEXT NOT NULL -- BundleHash\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "bundled_file" (\n'
            '  "path" TEXT NOT NULL PRIMARY KEY, -- the file\'s path from «PACHA · name»\n'
            "  -- RecordId: the Bundle record whose bundle delivered it\n"
            '  "record" TEXT NOT NULL\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "card_upload" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the CardUpload\n'
            '  "card" TEXT NOT NULL -- CardId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "carried_answer" (\n'
            "  -- RecordId: the answer copy that carries the answer\n"
            '  "copy" TEXT NOT NULL PRIMARY KEY,\n'
            '  "identifier" TEXT NOT NULL, -- RecordId: the carried answer\n'
            '  "type" TEXT NOT NULL, -- the carried record\'s type\n'
            '  "version" INTEGER NOT NULL, -- int: the carried record\'s format version\n'
            '  "author" TEXT NOT NULL, -- PersonId: who answered\n'
            '  "key" TEXT NOT NULL, -- ComputerKeyId: the key that the answer names\n'
            '  "time" TEXT NOT NULL, -- DateTime: when the person answered\n'
            '  "superseded_record" TEXT, -- RecordId: the version that it replaces\n'
            '  "body" TEXT NOT NULL, -- the answer\'s body as the JSON of its line\n'
            "  -- DateTime (D-371): when the answer itself arrived\n"
            '  "arrived_at" TEXT NOT NULL,\n'
            "  -- DateTime: when a coordinator's decision counted it (CE-7)\n"
            '  "counted_from" TEXT,\n'
            '  "line" TEXT NOT NULL -- Fingerprint: the SHA-256 of the answer\'s line (D-1092)\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "changed_card" (\n'
            '  "card" TEXT NOT NULL PRIMARY KEY, -- CardId: the card whose media changed\n'
            '  "record" TEXT NOT NULL -- RecordId: the latest record that named it\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "client_record" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY -- the identifier of the ClientRecord\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "clock_error" (\n'
            "  -- int: always 1, since the file keeps one error\n"
            '  "id" INTEGER NOT NULL PRIMARY KEY,\n'
            '  "error" INTEGER NOT NULL, -- int: microseconds that the computer\'s clock lags\n'
            '  "measured_at" TEXT NOT NULL, -- DateTime (D-371): the check\'s time\n'
            "  -- Optional[DateTime] (D-602): the first check of the episode in which it is off\n"
            '  "off_since" TEXT\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "computer_key" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the ComputerKey\n'
            '  "person" TEXT NOT NULL, -- PersonId\n'
            '  "computer" TEXT NOT NULL, -- ComputerId\n'
            '  "computer_key" TEXT NOT NULL, -- ComputerKeyId\n'
            '  "revoked" INTEGER NOT NULL\n'
            '    CHECK ("revoked" IN (0, 1)) -- bool\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "computer_key_revocation" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY -- the identifier of the ComputerKeyRevocation\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "confidentiality_commitment" (\n'
            "  -- RecordId: the record that carries the text\n"
            '  "record" TEXT NOT NULL PRIMARY KEY,\n'
            '  "organisation" TEXT NOT NULL, -- OrganisationId: whose members accept it\n'
            '  "text" TEXT NOT NULL, -- str: the text as the coordinator wrote it\n'
            '  "arrived_at" TEXT, -- Optional[DateTime] (D-371): empty while it waits\n'
            "  -- bool: the arrival check refused the record (D-370)\n"
            '  "refused" INTEGER NOT NULL\n'
            '    CHECK ("refused" IN (0, 1))\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "copied_answer" (\n'
            "  -- Fingerprint: the answer's line that this computer copied\n"
            '  "line" TEXT NOT NULL,\n'
            '  "folder" TEXT NOT NULL, -- the folder of the copy\n'
            "  -- DateTime: when a decision counts it, as the last copy states\n"
            '  "counted_from" TEXT,\n'
            '  PRIMARY KEY ("line", "folder")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "countersignature" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Countersignature\n'
            '  "key" TEXT NOT NULL, -- ComputerKeyId\n'
            '  "signed_by" TEXT NOT NULL, -- ComputerKeyId\n'
            '  "person" TEXT NOT NULL -- PersonId: whose key the record countersigns\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "display_name_record" (\n'
            "  -- RecordId: the Person record that gives the name\n"
            '  "record" TEXT NOT NULL PRIMARY KEY,\n'
            '  "person" TEXT NOT NULL, -- PersonId: the person whom the record names\n'
            '  "arrived_at" TEXT, -- Optional[DateTime] (D-371): empty while it waits\n'
            "  -- bool: the arrival check refused the record (D-370)\n"
            '  "refused" INTEGER NOT NULL\n'
            '    CHECK ("refused" IN (0, 1))\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "exchange_log" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the ExchangeLog\n'
            '  "computer_key" TEXT NOT NULL, -- ComputerKeyId: this computer\'s key\n'
            '  "started_at" TEXT NOT NULL, -- DateTime (D-371): its start\n'
            '  "finished_at" TEXT NOT NULL, -- DateTime (D-371): its end\n'
            '  "trigger" TEXT NOT NULL, -- SynchronisationTrigger\n'
            '  "scope" TEXT NOT NULL, -- SynchronisationScope\n'
            '  "sent_files" INTEGER NOT NULL, -- int: record files sent\n'
            '  "sent_records" INTEGER NOT NULL, -- int: records sent\n'
            '  "received_files" INTEGER NOT NULL, -- int: record files received\n'
            '  "received_records" INTEGER NOT NULL, -- int: records received\n'
            '  "outcome" TEXT NOT NULL, -- ExchangeOutcome\n'
            '  "reason" TEXT -- Optional[str]: why the exchange stopped\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "failed_upload" (\n'
            '  "path" TEXT NOT NULL PRIMARY KEY, -- the path of a medium or of a bundle\n'
            '  "failures" INTEGER NOT NULL -- int: its failed checks, three at most\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "field_readers" (\n'
            "  -- RecordId: the version's ObservationField record\n"
            '  "record" TEXT NOT NULL PRIMARY KEY,\n'
            '  "field" TEXT NOT NULL, -- ObservationFieldId: the field\n'
            '  "readers" TEXT, -- FieldReaders: who may read it; none for a deletion\n'
            '  "number" INTEGER NOT NULL, -- int: the version\'s number\n'
            '  "author" TEXT NOT NULL, -- PersonId: the coordinator who signed the version\n'
            '  "computer_key" TEXT NOT NULL, -- ComputerKeyId: the key that signed it\n'
            '  "arrival_stamp" TEXT -- DateTime (D-371); none while it waits\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "field_to_move" (\n'
            "  -- ObservationFieldId: a field that may lack answer copies\n"
            '  "field" TEXT NOT NULL PRIMARY KEY\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "folder_refusal" (\n'
            "  -- int: always 1, since a computer has one shared folder\n"
            '  "id" INTEGER NOT NULL PRIMARY KEY,\n'
            '  "refused_at" TEXT NOT NULL -- DateTime (D-371): the exchange that first met it\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "founding_record" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the FoundingRecord\n'
            '  "organisation" TEXT NOT NULL, -- OrganisationId\n'
            '  "computer_key" TEXT NOT NULL, -- ComputerKeyId\n'
            '  "spare_key" TEXT NOT NULL, -- SpareKey\n'
            '  "join_code" TEXT, -- Optional[JoinCode]\n'
            '  "client" TEXT, -- Optional[ClientId]\n'
            '  "fingerprint" TEXT -- Optional[Fingerprint]: the SHA-256 of the record\'s line\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "join_code" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the JoinCode\n'
            '  "organisation" TEXT NOT NULL -- OrganisationId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "late_act_group" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY -- the identifier of the LateActGroup\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "late_count" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- RecordId: the late act that counts\n'
            "  -- DateTime (D-371): the later of the two arrivals\n"
            '  "counted_from" TEXT NOT NULL,\n'
            '  "decision" TEXT NOT NULL, -- RecordId: the first decision that counts it\n'
            '  "reason" TEXT NOT NULL -- str: why the arrival check refused the act\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "listed_item" (\n'
            '  "folder" TEXT NOT NULL, -- str: the listed folder\'s path from «PACHA · name»\n'
            "  -- StoreItemId: the storage's identifier of the file or folder\n"
            '  "item" TEXT NOT NULL,\n'
            "  -- StoreItemId: the identifier of the folder that holds it\n"
            '  "parent" TEXT NOT NULL,\n'
            '  "name" TEXT NOT NULL, -- str: its name inside that folder\n'
            '  "is_folder" INTEGER NOT NULL\n'
            '    CHECK ("is_folder" IN (0, 1)), -- bool: the item is a folder\n'
            '  "size" INTEGER NOT NULL, -- int: its size in bytes\n'
            '  "modified" TEXT NOT NULL, -- str: the storage\'s time of its last change\n'
            "  -- bool: its content changed since the repair last looked\n"
            '  "changed" INTEGER NOT NULL\n'
            '    CHECK ("changed" IN (0, 1)),\n'
            '  PRIMARY KEY ("folder", "item")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "listing_mark" (\n'
            "  -- str: the listed folder's path from «PACHA · name»\n"
            '  "folder" TEXT NOT NULL PRIMARY KEY,\n'
            "  -- Optional[StoreItemId]: the folder's identifier; none if missing\n"
            '  "root" TEXT,\n'
            '  "mark" TEXT -- Optional[ListingMark]: none on a network drive\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "model_weights" (\n'
            '  "model" TEXT NOT NULL PRIMARY KEY, -- ModelId\n'
            '  "registered" INTEGER NOT NULL\n'
            '    CHECK ("registered" IN (0, 1)), -- bool: a Model record of it counts\n'
            "  -- bool: a deletion of its weights counts (D-853)\n"
            '  "retired" INTEGER NOT NULL\n'
            '    CHECK ("retired" IN (0, 1)),\n'
            '  "removed" INTEGER NOT NULL\n'
            '    CHECK ("removed" IN (0, 1)), -- bool: a removal of the model counts (D-228)\n'
            "  -- bool: a record says its file left the cloud store (D-895)\n"
            '  "gone" INTEGER NOT NULL\n'
            '    CHECK ("gone" IN (0, 1))\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "notary_stamp" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the NotaryStamp\n'
            '  "file" TEXT NOT NULL -- RecordFile\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "organisation" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Organisation\n'
            '  "name" TEXT NOT NULL, -- str\n'
            '  "default_data_licence" TEXT, -- Optional[str]\n'
            '  "default_media_licence" TEXT, -- Optional[str]\n'
            '  "recycle_bin_days" INTEGER NOT NULL, -- int\n'
            '  "default_grouping_interval" INTEGER NOT NULL, -- Duration\n'
            '  "arrival_photo_tolerance" INTEGER NOT NULL, -- Duration\n'
            '  "station_join_metres_with_name" REAL NOT NULL, -- float\n'
            '  "station_join_metres_any_name" REAL NOT NULL, -- float\n'
            '  "far_coordinates_metres" REAL, -- Optional[float]\n'
            '  "assignment_idle_days" INTEGER NOT NULL, -- int\n'
            '  "reminder_field_count" INTEGER NOT NULL, -- int\n'
            '  "reminder_wait_days" INTEGER NOT NULL, -- int\n'
            '  "includes_people_media" INTEGER NOT NULL\n'
            '    CHECK ("includes_people_media" IN (0, 1)), -- bool\n'
            '  "allows_clip_sound" INTEGER NOT NULL\n'
            '    CHECK ("allows_clip_sound" IN (0, 1)), -- bool\n'
            '  "frames_per_second" REAL NOT NULL, -- float\n'
            '  "crops_per_track" INTEGER NOT NULL, -- int\n'
            '  "test_share" REAL NOT NULL, -- float\n'
            '  "minimum_held_back_stations" INTEGER NOT NULL, -- int\n'
            '  "maximum_draws" INTEGER NOT NULL, -- int\n'
            '  "minimum_crops" INTEGER NOT NULL, -- int\n'
            '  "default_threshold" REAL NOT NULL, -- float\n'
            '  "default_independence_interval" INTEGER NOT NULL, -- Duration\n'
            '  "minimum_stations_with_effort" INTEGER NOT NULL, -- int\n'
            '  "minimum_detections_per_species" INTEGER NOT NULL, -- int\n'
            '  "national_threat_list" TEXT, -- Optional[str]\n'
            '  "experts_check_size" INTEGER NOT NULL, -- int\n'
            '  "calibration_clock_on" INTEGER NOT NULL\n'
            '    CHECK ("calibration_clock_on" IN (0, 1)), -- bool\n'
            '  "has_active_expert" INTEGER NOT NULL\n'
            '    CHECK ("has_active_expert" IN (0, 1)), -- bool\n'
            '  "minimum_effort" INTEGER, -- Optional[int]\n'
            '  "inference_time_limit" INTEGER NOT NULL, -- Duration\n'
            '  "inference_frame_stride" INTEGER, -- Optional[int]\n'
            '  "calibration_schedule" TEXT -- Optional[Schedule]\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "organisation_folder" (\n'
            "  -- int: always 1, since a computer has one folder\n"
            '  "id" INTEGER NOT NULL PRIMARY KEY,\n'
            '  "root" TEXT, -- Optional[str]: the path of «PACHA · name» in the store\n'
            '  "shared" TEXT, -- Optional[str]: the path of a lone shared folder\n'
            '  "coordinators" TEXT, -- Optional[str]: the path of a lone coordinators\' folder\n'
            '  "third" TEXT, -- Optional[str]: the path of a lone third folder\n'
            '  "storage" TEXT NOT NULL, -- StorageKind: the storage that holds the folder\n'
            '  "founder_key" TEXT -- Optional[str]: the founder\'s public key, if she joined\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "person" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Person\n'
            '  "display_name" TEXT, -- Optional[str]\n'
            '  "full_name" TEXT, -- Optional[str]\n'
            '  "contact" TEXT, -- Optional[str]\n'
            '  "status" TEXT NOT NULL, -- PersonStatus\n'
            '  "anonymised" INTEGER NOT NULL\n'
            '    CHECK ("anonymised" IN (0, 1)), -- bool\n'
            '  "language" TEXT NOT NULL, -- InterfaceLanguage\n'
            '  "last_batch_size" INTEGER, -- Optional[int]\n'
            '  "last_review_batch_size" INTEGER, -- Optional[int]\n'
            '  "median_time_with_proposals" INTEGER, -- Optional[Duration]\n'
            '  "median_time_without_proposals" INTEGER, -- Optional[Duration]\n'
            '  "awaiting_role" INTEGER NOT NULL\n'
            '    CHECK ("awaiting_role" IN (0, 1)), -- bool\n'
            '  "specialties" TEXT NOT NULL, -- frozenset[TaxonomicGroupId]\n'
            '  "organisation" TEXT NOT NULL, -- A29: Organisation\n'
            "  -- Optional[str]: the version read of her file in the shared folder\n"
            '  "names_version" TEXT,\n'
            "  -- Optional[str]: the version read of her file in the coordinators' folder\n"
            '  "contact_version" TEXT\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "person_file" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the PersonFile\n'
            '  "person" TEXT NOT NULL -- PersonId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "person_file_erasure" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY -- the identifier of the PersonFileErasure\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "person_removal" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY -- the identifier of the PersonRemoval\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "received_file" (\n'
            '  "path" TEXT NOT NULL PRIMARY KEY, -- the file\'s path from «PACHA · name»\n'
            '  "file_key" TEXT, -- ComputerKeyId: the key its first line names\n'
            '  "folder" TEXT, -- SharedFolder: the folder its first line names\n'
            '  "number" INTEGER, -- int: its place in its key\'s series\n'
            '  "fingerprint" TEXT, -- Fingerprint: its own, once it passed\n'
            "  -- FileState: accepted, rejected, waiting or left unread\n"
            '  "state" TEXT NOT NULL,\n'
            '  "reason" TEXT, -- Optional[str]: why it was rejected, waits or is left unread\n'
            '  "arrived_at" TEXT, -- DateTime (D-371): the later stamp\n'
            '  "seen_at" TEXT NOT NULL, -- DateTime (D-371): when this computer saw it\n'
            '  "content" TEXT, -- Optional[str]: its lines while it waits\n'
            '  "unread_format" INTEGER, -- Optional[int]: its format while left unread\n'
            '  "blanked_content" TEXT, -- Optional[str]: its lines without taken texts\n'
            '  "content_sha256" TEXT -- Optional[str]: the hash of what a backup copies\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "record" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the Record\n'
            '  "identifier" TEXT NOT NULL, -- RecordId\n'
            '  "type" TEXT NOT NULL, -- str\n'
            '  "version" INTEGER NOT NULL, -- int\n'
            '  "author" TEXT NOT NULL, -- PersonId\n'
            '  "key" TEXT NOT NULL, -- ComputerKeyId\n'
            '  "time" TEXT NOT NULL, -- DateTime\n'
            '  "superseded_record" TEXT, -- Optional[RecordId]\n'
            '  "body" TEXT NOT NULL, -- dict[str, object]\n'
            '  "verdict" TEXT NOT NULL, -- Verdict\n'
            '  "reason" TEXT, -- Optional[str]\n'
            '  "arrived_at" TEXT NOT NULL, -- DateTime (D-371): its file\'s later stamp\n'
            '  "file" TEXT NOT NULL, -- Fingerprint: the file that carried it\n'
            '  "line" TEXT NOT NULL -- Fingerprint (D-1092): the SHA-256 of its line\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "record_file" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the RecordFile\n'
            '  "folder" TEXT NOT NULL -- SharedFolder\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "refused_act" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the RefusedAct\n'
            '  "record" TEXT NOT NULL, -- RecordId\n'
            '  "reason" TEXT NOT NULL, -- str\n'
            "  -- bool: it only arrived after its author's access or role ended (CE-7)\n"
            '  "coordinator_may_count" INTEGER NOT NULL\n'
            '    CHECK ("coordinator_may_count" IN (0, 1))\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "registration_rejection" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the RegistrationRejection\n'
            '  "key" TEXT NOT NULL, -- ComputerKeyId\n'
            '  "signed_by" TEXT NOT NULL, -- ComputerKeyId\n'
            '  "reason" TEXT NOT NULL, -- str\n'
            '  "person" TEXT NOT NULL -- PersonId: whom the refused registration names\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "resent_record" (\n'
            '  "line" TEXT NOT NULL, -- Fingerprint: the line as its author signed it\n'
            '  "file" TEXT NOT NULL, -- Fingerprint: the file that holds the record again\n'
            '  "identifier" TEXT NOT NULL, -- RecordId\n'
            '  "type" TEXT NOT NULL, -- str\n'
            '  "superseded_record" TEXT, -- Optional[RecordId]\n'
            '  "field" TEXT, -- str: the field that an answer names, whatever it reads\n'
            '  PRIMARY KEY ("line", "file")\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "reused_record" (\n'
            "  -- Fingerprint (D-1092): the SHA-256 of its line\n"
            '  "line" TEXT NOT NULL PRIMARY KEY,\n'
            '  "identifier" TEXT NOT NULL, -- RecordId: the identifier it reuses\n'
            '  "type" TEXT NOT NULL, -- str\n'
            '  "version" INTEGER NOT NULL, -- int\n'
            '  "author" TEXT NOT NULL, -- PersonId\n'
            '  "key" TEXT NOT NULL, -- ComputerKeyId\n'
            '  "time" TEXT NOT NULL, -- DateTime\n'
            '  "superseded_record" TEXT, -- Optional[RecordId]\n'
            '  "body" TEXT NOT NULL, -- dict[str, object]\n'
            '  "arrived_at" TEXT NOT NULL, -- DateTime (D-371): its file\'s later stamp\n'
            '  "file" TEXT NOT NULL -- Fingerprint: the file that carried it\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "role_grant" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the RoleGrant\n'
            '  "role" TEXT NOT NULL, -- Role\n'
            '  "validity" TEXT NOT NULL, -- Interval[DateTime]\n'
            '  "removed_at" TEXT, -- Optional[DateTime]\n'
            '  "escalation_days" INTEGER, -- Optional[int]\n'
            '  "review_batch_days" INTEGER, -- Optional[int]\n'
            '  "state" TEXT NOT NULL, -- RoleGrantState\n'
            '  "person" TEXT NOT NULL -- A30: Person\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "spare_key" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the SpareKey\n'
            '  "person" TEXT NOT NULL -- PersonId\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "storage_client" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY, -- the identifier of the StorageClient\n'
            '  "client_id" TEXT NOT NULL, -- ClientId\n'
            '  "secret_expiry" TEXT, -- Optional[Date]: the day the secret expires\n'
            '  "audience" TEXT -- Optional[ClientAudience]: whom the client admits\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "store_room" (\n'
            "  -- int: always 1, since a computer has one store\n"
            '  "id" INTEGER NOT NULL PRIMARY KEY,\n'
            '  "writes" TEXT NOT NULL, -- StoreWrites\n'
            '  "writes_since" TEXT NOT NULL, -- DateTime (D-371): when that state began\n'
            '  "items" INTEGER, -- Optional[int]: the last count of items\n'
            '  "counted_at" TEXT, -- Optional[DateTime] (D-371): its time\n'
            '  "room_low_since" TEXT, -- Optional[DateTime] (D-371): warned\n'
            '  "items_high_since" TEXT -- Optional[DateTime] (D-890): told\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "store_silence" (\n'
            "  -- int: always 1, since a computer has one store\n"
            '  "id" INTEGER NOT NULL PRIMARY KEY,\n'
            '  "computer_key" TEXT NOT NULL -- ComputerKeyId: the key whose exchange met it\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "third_folder_act" (\n'
            "  -- RecordId: an act that admits experts and specialists\n"
            '  "record" TEXT NOT NULL PRIMARY KEY,\n'
            '  "computer_key" TEXT NOT NULL, -- ComputerKeyId: the key that signed it\n'
            '  "arrival_stamp" TEXT, -- DateTime (D-371): the later stamp of its file\n'
            "  -- bool: this computer made the folder while this act named its maker\n"
            '  "made" INTEGER NOT NULL\n'
            '    CHECK ("made" IN (0, 1))\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "unvouched_copy" (\n'
            '  "path" TEXT NOT NULL PRIMARY KEY, -- the copy\'s path from «PACHA · name»\n'
            "  -- DateTime (D-371): when this computer first saw it so\n"
            '  "seen_at" TEXT NOT NULL\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "upload_task" (\n'
            "  -- CardId: the card whose files the task uploads\n"
            '  "card" TEXT NOT NULL PRIMARY KEY,\n'
            '  "task" TEXT NOT NULL, -- TaskId: the card\'s task in the list (D-1059)\n'
            '  "state" TEXT NOT NULL, -- UploadTaskState: why the upload did not finish\n'
            "  -- Optional[DateTime] (D-371): the later stamp of its last restart\n"
            '  "restart_stamp" TEXT,\n'
            '  "restart_record" TEXT -- Optional[RecordId]: the record of its last restart\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "uploaded_medium" (\n'
            '  "medium" TEXT NOT NULL PRIMARY KEY, -- MediaId: the medium\n'
            '  "checked_at" TEXT NOT NULL -- DateTime (D-371): the check that matched\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "vacated_place" (\n'
            "  -- int: tells apart two rows of one place\n"
            '  "number" INTEGER NOT NULL PRIMARY KEY,\n'
            '  "arrived_at" TEXT NOT NULL, -- DateTime (D-371): the stamp it left\n'
            '  "identifier" TEXT NOT NULL -- RecordId: the record whose copy left\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "weights_file" (\n'
            '  "path" TEXT NOT NULL PRIMARY KEY, -- str: the file\'s path from «PACHA · name»\n'
            '  "model" TEXT NOT NULL, -- ModelId\n'
            '  "size" INTEGER NOT NULL -- int: the file\'s size in bytes\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "witness_record" (\n'
            '  "id" TEXT NOT NULL PRIMARY KEY -- the identifier of the WitnessRecord\n'
            ") STRICT"
        ),
        ('CREATE INDEX "carried_answer_by_identifier"\n  ON "carried_answer" ("identifier")'),
        ('CREATE INDEX "field_readers_by_field"\n  ON "field_readers" ("field")'),
        ('CREATE INDEX "person_by_contact"\n  ON "person" ("contact")'),
        ('CREATE INDEX "person_by_display_name"\n  ON "person" ("display_name")'),
        ('CREATE INDEX "person_by_full_name"\n  ON "person" ("full_name")'),
        ('CREATE INDEX "person_by_organisation"\n  ON "person" ("organisation")'),
        ('CREATE INDEX "record_by_superseded_record"\n  ON "record" ("superseded_record")'),
        ('CREATE INDEX "record_by_type_arrived_at"\n  ON "record" ("type", "arrived_at")'),
        ('CREATE INDEX "reused_record_by_identifier"\n  ON "reused_record" ("identifier")'),
        ('CREATE INDEX "role_grant_by_person"\n  ON "role_grant" ("person")'),
        ('CREATE INDEX "weights_file_by_model"\n  ON "weights_file" ("model")'),
        (
            'CREATE TABLE "subscriber_checkpoint" (\n'
            '  "subscriber" TEXT NOT NULL PRIMARY KEY, -- the module whose subscriber keeps it\n'
            '  "stamp" TEXT NOT NULL, -- DateTime: the later notary stamp of the file\n'
            '  "record" TEXT NOT NULL, -- RecordId\n'
            '  "arrived" INTEGER NOT NULL -- int: the records arrived up to this key\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "subscriber_reactions" (\n'
            '  "subscriber" TEXT NOT NULL PRIMARY KEY, -- the module whose subscriber keeps it\n'
            '  "declaration" TEXT NOT NULL -- JSON: the handler of each type, and REBUILT\n'
            ") STRICT"
        ),
        (
            'CREATE TABLE "subscriber_waiting" (\n'
            "  -- Fingerprint: the line of a waiting record that a handler applied\n"
            '  "line" TEXT NOT NULL PRIMARY KEY\n'
            ") STRICT"
        ),
    ),
)


def open_own_file(folder: Path) -> OwnFile:
    """Open the module's own file for writing, in WAL mode, with its tables current.

    Args:
        folder: PACHA's data folder, which holds one file per module.

    Returns:
        The file, which a with block closes. Its outcome tells the module's subscriber whether
        to replay the record files (S2 of D-1061).
    """
    return OwnFile.prepare(open_file(own_file_path(folder, TABLES.module)), TABLES)
