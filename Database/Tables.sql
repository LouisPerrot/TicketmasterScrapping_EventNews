-- ============================================================
-- event_management — init script (synced with current DB)
-- ============================================================

DROP DATABASE IF EXISTS event_management;
CREATE DATABASE event_management
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_0900_ai_ci;
USE event_management;

-- ------------------------------------------------------------
-- Table for artists
-- ------------------------------------------------------------
CREATE TABLE `artist` (
  `IdArtist`        INT           NOT NULL AUTO_INCREMENT,             -- Primary key
  `ticketmaster_id` VARCHAR(255)  DEFAULT NULL,                        -- Ticketmaster ID for the artist
  `name`            VARCHAR(255)  NOT NULL,                            -- Artist name
  `type`            VARCHAR(50)   DEFAULT NULL,                        -- Artist type (e.g. person, group)
  `locale`          VARCHAR(10)   DEFAULT NULL,                        -- Locale/language (e.g. en-us)
  `url`             VARCHAR(512)  DEFAULT NULL,                        -- URL to the artist's Ticketmaster page
  `images`          JSON          DEFAULT NULL,                        -- JSON data for images
  `external_links`  JSON          DEFAULT NULL,                        -- External links (social media, website, etc.)
  `classifications` JSON          DEFAULT NULL,                        -- Classification info (segment, genre, sub-genre)
  `info`            TEXT,                                              -- Additional information
  `please_note`     TEXT,                                              -- Special notes to display to users
  `created_at`      TIMESTAMP     NULL DEFAULT CURRENT_TIMESTAMP,      -- Record creation timestamp
  PRIMARY KEY (`IdArtist`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ------------------------------------------------------------
-- Table for venues
-- ------------------------------------------------------------
CREATE TABLE `venue` (
  `IdVenue`         INT            NOT NULL AUTO_INCREMENT,            -- Primary key
  `ticketmaster_id` VARCHAR(255)   DEFAULT NULL,                       -- Ticketmaster ID for the venue
  `name`            VARCHAR(255)   NOT NULL,                           -- Venue name
  `address`         VARCHAR(255)   DEFAULT NULL,                       -- Street address
  `city`            VARCHAR(100)   DEFAULT NULL,                       -- City
  `state`           VARCHAR(100)   DEFAULT NULL,                       -- State or region
  `country`         VARCHAR(50)    DEFAULT NULL,                       -- Country
  `postal_code`     VARCHAR(20)    DEFAULT NULL,                       -- Postal/ZIP code
  `latitude`        DECIMAL(10,8)  DEFAULT NULL,                       -- GPS latitude
  `longitude`       DECIMAL(11,8)  DEFAULT NULL,                       -- GPS longitude
  `capacity`        INT            DEFAULT NULL,                       -- Venue capacity (number of seats)
  `timezone`        VARCHAR(50)    DEFAULT NULL,                       -- Timezone (e.g. America/New_York)
  `images`          JSON           DEFAULT NULL,                       -- JSON data for venue images
  `created_at`      TIMESTAMP      NULL DEFAULT CURRENT_TIMESTAMP,     -- Record creation timestamp
  PRIMARY KEY (`IdVenue`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ------------------------------------------------------------
-- Table for events (main source)
-- ------------------------------------------------------------
CREATE TABLE `event` (
  `IdEvent`                INT           NOT NULL AUTO_INCREMENT,      -- Primary key
  `ticketmaster_event_id`  VARCHAR(255)  DEFAULT NULL,                 -- Ticketmaster event ID
  `name`                   VARCHAR(255)  DEFAULT NULL,                 -- Event name
  `searched_artist`        VARCHAR(255)  DEFAULT NULL,                 -- Artist name used in the search query
  `event_type`             VARCHAR(50)   DEFAULT NULL,                 -- Event type (e.g. concert, festival)
  `locale`                 VARCHAR(10)   DEFAULT NULL,                 -- Locale/language (e.g. en-us)
  `url`                    VARCHAR(512)  DEFAULT NULL,                 -- URL to the event page on Ticketmaster
  `event_date`             DATE          DEFAULT NULL,                 -- Event date (from dates.start.localDate)
  `venue_name`             VARCHAR(255)  DEFAULT NULL,                 -- Venue name (extracted from venue object)
  `city`                   VARCHAR(100)  DEFAULT NULL,                 -- City (extracted from venue object)
  `country`                VARCHAR(50)   DEFAULT NULL,                 -- Country (extracted from venue object)
  `dates`                  JSON          DEFAULT NULL,                 -- Full JSON date details (start, end, timezone)
  `status`                 VARCHAR(50)   DEFAULT NULL,                 -- Event status (e.g. onsale, cancelled)
  `images`                 JSON          DEFAULT NULL,                 -- JSON list of event images
  `price_ranges`           JSON          DEFAULT NULL,                 -- JSON price ranges (min, max, currency)
  `presale`                JSON          DEFAULT NULL,                 -- JSON presale information
  `seatmap`                JSON          DEFAULT NULL,                 -- JSON seating map details
  `classifications`        JSON          DEFAULT NULL,                 -- JSON classification details (segment, genre)
  `info`                   TEXT,                                       -- Additional information about the event
  `please_note`            TEXT,                                       -- Important notes to display to users
  `created_at`             TIMESTAMP     NULL DEFAULT CURRENT_TIMESTAMP, -- Record creation timestamp
  PRIMARY KEY (`IdEvent`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ------------------------------------------------------------
-- ODS table — stores raw event data as fetched from the API
-- ------------------------------------------------------------
CREATE TABLE `ods_event` (
  `ods_id`                 INT           NOT NULL AUTO_INCREMENT,      -- Primary key
  `IdEvent`                INT           DEFAULT NULL,                 -- Optional reference to the event table
  `artist_name`            VARCHAR(255)  NOT NULL,                     -- Artist name linked to this event
  `ticketmaster_event_id`  VARCHAR(255)  DEFAULT NULL,                 -- Ticketmaster event ID
  `event_name`             VARCHAR(255)  DEFAULT NULL,                 -- Event name
  `event_date`             DATE          DEFAULT NULL,                 -- Event date
  `venue_name`             VARCHAR(255)  DEFAULT NULL,                 -- Venue name
  `city`                   VARCHAR(100)  DEFAULT NULL,                 -- City
  `country`                VARCHAR(50)   DEFAULT NULL,                 -- Country
  `raw_data`               JSON          DEFAULT NULL,                 -- Full raw JSON payload from the API
  `inserted_at`            TIMESTAMP     NULL DEFAULT CURRENT_TIMESTAMP, -- Record insertion timestamp
  PRIMARY KEY (`ods_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ------------------------------------------------------------
-- DW table — cleaned data for reporting and analysis
-- ------------------------------------------------------------
CREATE TABLE `dw_event` (
  `dw_id`                  INT           NOT NULL AUTO_INCREMENT,      -- Primary key
  `artist_name`            VARCHAR(255)  NOT NULL,                     -- Artist name
  `ticketmaster_event_id`  VARCHAR(255)  DEFAULT NULL,                 -- Ticketmaster event ID
  `event_name`             VARCHAR(255)  DEFAULT NULL,                 -- Event name
  `event_date`             DATE          DEFAULT NULL,                 -- Event date
  `venue_name`             VARCHAR(255)  DEFAULT NULL,                 -- Venue name
  `city`                   VARCHAR(100)  DEFAULT NULL,                 -- City
  `country`                VARCHAR(50)   DEFAULT NULL,                 -- Country
  `min_price`              DECIMAL(10,2) DEFAULT NULL,                 -- Minimum ticket price
  `max_price`              DECIMAL(10,2) DEFAULT NULL,                 -- Maximum ticket price
  `currency`               VARCHAR(10)   DEFAULT NULL,                 -- Currency code (e.g. USD, EUR)
  `event_url`              VARCHAR(512)  DEFAULT NULL,                 -- URL to the event page
  `inserted_at`            TIMESTAMP     NULL DEFAULT CURRENT_TIMESTAMP, -- Record insertion timestamp
  PRIMARY KEY (`dw_id`),
  UNIQUE KEY `unique_dw_event` (`artist_name`, `ticketmaster_event_id`, `event_date`) -- Prevents duplicate events
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- ------------------------------------------------------------
-- Table for event counts per artist per website
-- (must be created after artist — FK dependency)
-- ------------------------------------------------------------
CREATE TABLE `event_on_website` (
  `IdArtist`     INT           NOT NULL,                               -- FK to artist table
  `artiste_name` VARCHAR(255)  DEFAULT NULL,                           -- Artist name (denormalized for convenience)
  `website`      VARCHAR(255)  NOT NULL,                               -- Website source (e.g. ticketmaster.com)
  `number_event` INT           NOT NULL,                               -- Number of events found for this artist on this website
  PRIMARY KEY (`IdArtist`, `website`),
  CONSTRAINT `event_on_website_ibfk_1`
    FOREIGN KEY (`IdArtist`) REFERENCES `artist` (`IdArtist`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb3;