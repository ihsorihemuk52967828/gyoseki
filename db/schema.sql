/*M!999999\- enable the sandbox mode */ 

SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT;
SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS;
SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION;
SET NAMES utf8mb4;
SET @OLD_TIME_ZONE=@@TIME_ZONE;
SET TIME_ZONE='+00:00';
SET @OLD_UNIQUE_CHECKS=@@UNIQUE_CHECKS, UNIQUE_CHECKS=0;
SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0;
SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO';
/*M!100616 SET @OLD_NOTE_VERBOSITY=@@NOTE_VERBOSITY, NOTE_VERBOSITY=0 */;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `achievement_attachments` (
  `achievement_id` bigint(20) unsigned NOT NULL,
  `attachment_id` bigint(20) unsigned NOT NULL,
  `attachment_type` varchar(50) DEFAULT NULL,
  `display_order` int(11) NOT NULL DEFAULT 0,
  PRIMARY KEY (`achievement_id`,`attachment_id`),
  KEY `idx_achievement_attachments_attachment` (`attachment_id`),
  CONSTRAINT `fk_achievement_attachments_achievement` FOREIGN KEY (`achievement_id`) REFERENCES `achievements` (`achievement_id`) ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `fk_achievement_attachments_attachment` FOREIGN KEY (`attachment_id`) REFERENCES `attachments` (`attachment_id`) ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `achievement_authors` (
  `achievement_id` bigint(20) unsigned NOT NULL,
  `person_id` bigint(20) unsigned NOT NULL,
  `author_name_display` varchar(300) DEFAULT NULL COMMENT '業績に記載された著者表記',
  `author_order` int(11) NOT NULL,
  `contribution` text DEFAULT NULL,
  `contribution_status` varchar(50) DEFAULT NULL,
  PRIMARY KEY (`achievement_id`,`person_id`),
  UNIQUE KEY `uq_achievement_author_order` (`achievement_id`,`author_order`),
  KEY `idx_achievement_authors_person` (`person_id`),
  CONSTRAINT `fk_achievement_authors_achievement` FOREIGN KEY (`achievement_id`) REFERENCES `achievements` (`achievement_id`) ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `fk_achievement_authors_person` FOREIGN KEY (`person_id`) REFERENCES `persons` (`person_id`) ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `achievement_categories` (
  `category_id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `category_code` varchar(30) NOT NULL,
  `category_name` varchar(200) NOT NULL,
  `parent_category_id` bigint(20) unsigned DEFAULT NULL,
  `display_order` int(11) NOT NULL DEFAULT 0,
  `is_active` tinyint(1) NOT NULL DEFAULT 1,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  PRIMARY KEY (`category_id`),
  UNIQUE KEY `uq_achievement_category_code` (`category_code`),
  KEY `idx_achievement_category_parent` (`parent_category_id`),
  CONSTRAINT `fk_achievement_category_parent` FOREIGN KEY (`parent_category_id`) REFERENCES `achievement_categories` (`category_id`) ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `achievement_category_links` (
  `achievement_id` bigint(20) unsigned NOT NULL,
  `category_id` bigint(20) unsigned NOT NULL,
  PRIMARY KEY (`achievement_id`,`category_id`),
  KEY `idx_achievement_category_links_category` (`category_id`),
  CONSTRAINT `fk_achievement_category_links_achievement` FOREIGN KEY (`achievement_id`) REFERENCES `achievements` (`achievement_id`) ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `fk_achievement_category_links_category` FOREIGN KEY (`category_id`) REFERENCES `achievement_categories` (`category_id`) ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `achievement_details` (
  `achievement_id` bigint(20) unsigned NOT NULL,
  `publisher` varchar(300) DEFAULT NULL,
  `journal_name` varchar(300) DEFAULT NULL,
  `conference_name` varchar(300) DEFAULT NULL,
  `volume` varchar(50) DEFAULT NULL,
  `issue` varchar(50) DEFAULT NULL,
  `pages` varchar(100) DEFAULT NULL,
  `isbn` varchar(30) DEFAULT NULL,
  `doi` varchar(255) DEFAULT NULL,
  `url` varchar(1000) DEFAULT NULL,
  `language` varchar(50) DEFAULT NULL,
  `remarks` text DEFAULT NULL,
  PRIMARY KEY (`achievement_id`),
  CONSTRAINT `fk_achievement_details_achievement` FOREIGN KEY (`achievement_id`) REFERENCES `achievements` (`achievement_id`) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `achievements` (
  `achievement_id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `researcher_id` bigint(20) unsigned NOT NULL,
  `achievement_type` varchar(50) NOT NULL,
  `title` varchar(500) NOT NULL,
  `subtitle` varchar(500) DEFAULT NULL,
  `title_en` varchar(500) DEFAULT NULL,
  `date_display` varchar(100) DEFAULT NULL,
  `date_start` date DEFAULT NULL,
  `date_end` date DEFAULT NULL,
  `publication_status` varchar(50) DEFAULT NULL,
  `abstract` text DEFAULT NULL,
  `peer_reviewed` tinyint(1) DEFAULT NULL,
  `is_single_authored` tinyint(1) DEFAULT NULL,
  `is_public` tinyint(1) NOT NULL DEFAULT 0,
  `display_order` int(11) NOT NULL DEFAULT 0,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  `deleted_at` datetime DEFAULT NULL,
  PRIMARY KEY (`achievement_id`),
  KEY `idx_achievements_researcher` (`researcher_id`),
  KEY `idx_achievements_type` (`achievement_type`),
  KEY `idx_achievements_date` (`date_start`),
  KEY `idx_achievements_public` (`is_public`),
  KEY `idx_achievements_deleted` (`deleted_at`),
  CONSTRAINT `fk_achievements_researcher` FOREIGN KEY (`researcher_id`) REFERENCES `researchers` (`researcher_id`) ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `admin_users` (
  `user_id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `username` varchar(100) NOT NULL,
  `password_hash` varchar(255) NOT NULL,
  `display_name` varchar(200) NOT NULL,
  `role` varchar(30) NOT NULL DEFAULT 'editor',
  `is_active` tinyint(1) NOT NULL DEFAULT 1,
  `last_login_at` datetime DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  `researcher_id` bigint(20) unsigned DEFAULT NULL,
  `must_change_password` tinyint(4) NOT NULL DEFAULT 0,
  `recovery_code_hash` varchar(255) DEFAULT NULL,
  PRIMARY KEY (`user_id`),
  UNIQUE KEY `uq_admin_users_username` (`username`),
  UNIQUE KEY `uq_admin_users_researcher` (`researcher_id`),
  KEY `idx_admin_users_active` (`is_active`),
  CONSTRAINT `fk_admin_users_researcher` FOREIGN KEY (`researcher_id`) REFERENCES `researchers` (`researcher_id`) ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `attachments` (
  `attachment_id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `original_filename` varchar(255) NOT NULL,
  `stored_filename` varchar(255) NOT NULL,
  `storage_path` varchar(1000) NOT NULL,
  `mime_type` varchar(100) DEFAULT NULL,
  `file_size` bigint(20) unsigned DEFAULT NULL,
  `checksum_sha256` char(64) DEFAULT NULL,
  `is_public` tinyint(1) NOT NULL DEFAULT 0,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  PRIMARY KEY (`attachment_id`),
  KEY `idx_attachments_checksum` (`checksum_sha256`),
  KEY `idx_attachments_public` (`is_public`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `audit_logs` (
  `log_id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `user_id` bigint(20) unsigned DEFAULT NULL,
  `action` varchar(30) NOT NULL,
  `table_name` varchar(100) NOT NULL,
  `record_id` bigint(20) unsigned DEFAULT NULL,
  `old_values` longtext DEFAULT NULL,
  `new_values` longtext DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  PRIMARY KEY (`log_id`),
  KEY `idx_audit_logs_user` (`user_id`),
  KEY `idx_audit_logs_target` (`table_name`,`record_id`),
  KEY `idx_audit_logs_created` (`created_at`),
  CONSTRAINT `fk_audit_logs_user` FOREIGN KEY (`user_id`) REFERENCES `admin_users` (`user_id`) ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `career_records` (
  `career_id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `researcher_id` bigint(20) unsigned NOT NULL,
  `institution` varchar(200) NOT NULL,
  `department` varchar(200) DEFAULT NULL,
  `position` varchar(200) DEFAULT NULL,
  `start_date_display` varchar(100) DEFAULT NULL,
  `start_date` date DEFAULT NULL,
  `end_date_display` varchar(100) DEFAULT NULL,
  `end_date` date DEFAULT NULL,
  `remarks` text DEFAULT NULL,
  `display_order` int(11) NOT NULL DEFAULT 0,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  `deleted_at` datetime DEFAULT NULL,
  `is_public` tinyint(1) NOT NULL DEFAULT 0,
  PRIMARY KEY (`career_id`),
  KEY `idx_career_researcher` (`researcher_id`),
  KEY `idx_career_start_date` (`start_date`),
  CONSTRAINT `fk_career_researcher` FOREIGN KEY (`researcher_id`) REFERENCES `researchers` (`researcher_id`) ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `education_activities` (
  `activity_id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `researcher_id` bigint(20) unsigned NOT NULL,
  `title` varchar(500) NOT NULL,
  `date_display` varchar(500) DEFAULT NULL,
  `start_date` date DEFAULT NULL,
  `end_date` date DEFAULT NULL,
  `description` text DEFAULT NULL,
  `is_public` tinyint(1) NOT NULL DEFAULT 0,
  `display_order` int(11) NOT NULL DEFAULT 0,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  `deleted_at` datetime DEFAULT NULL,
  PRIMARY KEY (`activity_id`),
  KEY `idx_education_activities_researcher` (`researcher_id`),
  KEY `idx_education_activities_start_date` (`start_date`),
  KEY `idx_education_activities_public` (`is_public`),
  CONSTRAINT `fk_education_activities_researcher` FOREIGN KEY (`researcher_id`) REFERENCES `researchers` (`researcher_id`) ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `education_activity_categories` (
  `category_id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `category_code` varchar(20) NOT NULL,
  `category_name` varchar(200) NOT NULL,
  `display_order` int(11) NOT NULL DEFAULT 0,
  `is_active` tinyint(1) NOT NULL DEFAULT 1,
  PRIMARY KEY (`category_id`),
  UNIQUE KEY `uq_education_activity_category_code` (`category_code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `education_activity_category_links` (
  `activity_id` bigint(20) unsigned NOT NULL,
  `category_id` bigint(20) unsigned NOT NULL,
  PRIMARY KEY (`activity_id`,`category_id`),
  KEY `idx_education_activity_links_category` (`category_id`),
  CONSTRAINT `fk_education_activity_links_activity` FOREIGN KEY (`activity_id`) REFERENCES `education_activities` (`activity_id`) ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `fk_education_activity_links_category` FOREIGN KEY (`category_id`) REFERENCES `education_activity_categories` (`category_id`) ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `education_records` (
  `education_id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `researcher_id` bigint(20) unsigned NOT NULL,
  `institution` varchar(200) NOT NULL,
  `faculty` varchar(200) DEFAULT NULL,
  `department` varchar(200) DEFAULT NULL,
  `course` varchar(200) DEFAULT NULL,
  `event_type` varchar(50) NOT NULL,
  `event_date_display` varchar(100) DEFAULT NULL,
  `event_date` date DEFAULT NULL,
  `degree` varchar(200) DEFAULT NULL,
  `remarks` text DEFAULT NULL,
  `display_order` int(11) NOT NULL DEFAULT 0,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  `deleted_at` datetime DEFAULT NULL,
  `is_public` tinyint(1) NOT NULL DEFAULT 0,
  PRIMARY KEY (`education_id`),
  KEY `idx_education_researcher` (`researcher_id`),
  KEY `idx_education_date` (`event_date`),
  CONSTRAINT `fk_education_researcher` FOREIGN KEY (`researcher_id`) REFERENCES `researchers` (`researcher_id`) ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `export_category_mappings` (
  `mapping_id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `template_id` bigint(20) unsigned NOT NULL,
  `source_type` varchar(50) NOT NULL,
  `source_category_code` varchar(30) NOT NULL,
  `output_category_name` varchar(200) NOT NULL,
  `display_order` int(11) NOT NULL DEFAULT 0,
  PRIMARY KEY (`mapping_id`),
  UNIQUE KEY `uq_export_category_mapping` (`template_id`,`source_type`,`source_category_code`),
  KEY `idx_export_category_template` (`template_id`),
  CONSTRAINT `fk_export_category_template` FOREIGN KEY (`template_id`) REFERENCES `export_templates` (`template_id`) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `export_templates` (
  `template_id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `template_name` varchar(200) NOT NULL,
  `template_type` varchar(50) NOT NULL,
  `template_path` varchar(1000) DEFAULT NULL,
  `is_active` tinyint(1) NOT NULL DEFAULT 1,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  PRIMARY KEY (`template_id`),
  KEY `idx_export_templates_active` (`is_active`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `persons` (
  `person_id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `name_ja` varchar(200) NOT NULL,
  `name_kana` varchar(200) DEFAULT NULL,
  `name_en` varchar(200) DEFAULT NULL,
  `affiliation` varchar(300) DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  PRIMARY KEY (`person_id`),
  KEY `idx_persons_name` (`name_ja`),
  KEY `idx_persons_kana` (`name_kana`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `qualifications` (
  `qualification_id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `researcher_id` bigint(20) unsigned NOT NULL,
  `qualification_name` varchar(200) NOT NULL,
  `acquired_date` date DEFAULT NULL,
  `date_display` varchar(100) DEFAULT NULL,
  `registration_number` varchar(100) DEFAULT NULL,
  `issuer` varchar(200) DEFAULT NULL,
  `remarks` text DEFAULT NULL,
  `display_order` int(11) NOT NULL DEFAULT 0,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  `deleted_at` datetime DEFAULT NULL,
  `is_public` tinyint(1) NOT NULL DEFAULT 0,
  PRIMARY KEY (`qualification_id`),
  KEY `idx_qualifications_researcher` (`researcher_id`),
  CONSTRAINT `fk_qualifications_researcher` FOREIGN KEY (`researcher_id`) REFERENCES `researchers` (`researcher_id`) ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `research_grant_members` (
  `grant_member_id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `grant_id` bigint(20) unsigned NOT NULL,
  `person_id` bigint(20) unsigned DEFAULT NULL,
  `person_name` varchar(200) NOT NULL,
  `member_role` varchar(100) DEFAULT NULL,
  `display_order` int(11) NOT NULL DEFAULT 0,
  PRIMARY KEY (`grant_member_id`),
  KEY `idx_grant_members_grant` (`grant_id`),
  KEY `idx_grant_members_person` (`person_id`),
  CONSTRAINT `fk_grant_members_grant` FOREIGN KEY (`grant_id`) REFERENCES `research_grants` (`grant_id`) ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `fk_grant_members_person` FOREIGN KEY (`person_id`) REFERENCES `persons` (`person_id`) ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `research_grants` (
  `grant_id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `researcher_id` bigint(20) unsigned NOT NULL,
  `grant_type` varchar(50) NOT NULL,
  `research_title` varchar(500) NOT NULL,
  `role` varchar(50) DEFAULT NULL,
  `granting_organization` varchar(300) DEFAULT NULL,
  `collaborating_organization` varchar(500) DEFAULT NULL,
  `grant_number` varchar(100) DEFAULT NULL,
  `start_date` date DEFAULT NULL,
  `end_date` date DEFAULT NULL,
  `date_display` varchar(100) DEFAULT NULL,
  `amount` decimal(15,2) DEFAULT NULL,
  `amount_unit` varchar(20) DEFAULT NULL,
  `description` text DEFAULT NULL,
  `results` text DEFAULT NULL,
  `is_public` tinyint(1) NOT NULL DEFAULT 0,
  `display_order` int(11) NOT NULL DEFAULT 0,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  `deleted_at` datetime DEFAULT NULL,
  PRIMARY KEY (`grant_id`),
  KEY `idx_research_grants_researcher` (`researcher_id`),
  KEY `idx_research_grants_type` (`grant_type`),
  KEY `idx_research_grants_start_date` (`start_date`),
  KEY `idx_research_grants_public` (`is_public`),
  CONSTRAINT `fk_research_grants_researcher` FOREIGN KEY (`researcher_id`) REFERENCES `researchers` (`researcher_id`) ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `researcher_private` (
  `researcher_id` bigint(20) unsigned NOT NULL,
  `birth_date` date DEFAULT NULL,
  `nationality` varchar(100) DEFAULT NULL,
  `address` text DEFAULT NULL,
  `email_private` varchar(254) DEFAULT NULL,
  `phone_home` varchar(50) DEFAULT NULL,
  `phone_mobile` varchar(50) DEFAULT NULL,
  `emergency_contact` text DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  `gender` varchar(20) DEFAULT NULL,
  `nickname` varchar(100) DEFAULT NULL,
  `nickname_kana` varchar(100) DEFAULT NULL,
  PRIMARY KEY (`researcher_id`),
  CONSTRAINT `fk_researcher_private_researcher` FOREIGN KEY (`researcher_id`) REFERENCES `researchers` (`researcher_id`) ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `researchers` (
  `researcher_id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `name_ja` varchar(100) NOT NULL,
  `name_kana` varchar(100) DEFAULT NULL,
  `name_en` varchar(200) DEFAULT NULL,
  `research_field` text DEFAULT NULL,
  `research_keywords` text DEFAULT NULL,
  `profile_text` text DEFAULT NULL,
  `is_active` tinyint(1) NOT NULL DEFAULT 1,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  `deleted_at` datetime DEFAULT NULL,
  `affiliation` varchar(300) DEFAULT NULL,
  `position` varchar(200) DEFAULT NULL,
  `profile_slug` varchar(100) DEFAULT NULL,
  `profile_image_id` bigint(20) unsigned DEFAULT NULL,
  `website_url` varchar(1000) DEFAULT NULL,
  `orcid` varchar(100) DEFAULT NULL,
  `researchmap_url` varchar(1000) DEFAULT NULL,
  `is_public` tinyint(1) NOT NULL DEFAULT 0,
  PRIMARY KEY (`researcher_id`),
  UNIQUE KEY `uq_researchers_profile_slug` (`profile_slug`),
  KEY `idx_researchers_name` (`name_ja`),
  KEY `idx_researchers_active` (`is_active`),
  KEY `fk_researchers_profile_image` (`profile_image_id`),
  CONSTRAINT `fk_researchers_profile_image` FOREIGN KEY (`profile_image_id`) REFERENCES `attachments` (`attachment_id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `social_activities` (
  `social_activity_id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `researcher_id` bigint(20) unsigned NOT NULL,
  `category_id` bigint(20) unsigned NOT NULL,
  `title` varchar(500) NOT NULL,
  `organizer` varchar(300) DEFAULT NULL,
  `date_display` varchar(100) DEFAULT NULL,
  `start_date` date DEFAULT NULL,
  `end_date` date DEFAULT NULL,
  `description` text DEFAULT NULL,
  `is_public` tinyint(1) NOT NULL DEFAULT 0,
  `display_order` int(11) NOT NULL DEFAULT 0,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  `deleted_at` datetime DEFAULT NULL,
  PRIMARY KEY (`social_activity_id`),
  KEY `idx_social_activities_researcher` (`researcher_id`),
  KEY `idx_social_activities_category` (`category_id`),
  KEY `idx_social_activities_start_date` (`start_date`),
  KEY `idx_social_activities_public` (`is_public`),
  CONSTRAINT `fk_social_activities_category` FOREIGN KEY (`category_id`) REFERENCES `social_activity_categories` (`category_id`) ON UPDATE CASCADE,
  CONSTRAINT `fk_social_activities_researcher` FOREIGN KEY (`researcher_id`) REFERENCES `researchers` (`researcher_id`) ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `social_activity_categories` (
  `category_id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `category_code` varchar(20) NOT NULL,
  `category_name` varchar(200) NOT NULL,
  `display_order` int(11) NOT NULL DEFAULT 0,
  `is_active` tinyint(1) NOT NULL DEFAULT 1,
  PRIMARY KEY (`category_id`),
  UNIQUE KEY `uq_social_activity_category_code` (`category_code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `society_memberships` (
  `membership_id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `researcher_id` bigint(20) unsigned NOT NULL,
  `organization_name` varchar(200) NOT NULL,
  `membership_type` varchar(100) DEFAULT NULL,
  `start_date` date DEFAULT NULL,
  `end_date` date DEFAULT NULL,
  `remarks` text DEFAULT NULL,
  `display_order` int(11) NOT NULL DEFAULT 0,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  `deleted_at` datetime DEFAULT NULL,
  `is_public` tinyint(1) NOT NULL DEFAULT 0,
  PRIMARY KEY (`membership_id`),
  KEY `idx_memberships_researcher` (`researcher_id`),
  KEY `idx_memberships_organization` (`organization_name`),
  CONSTRAINT `fk_memberships_researcher` FOREIGN KEY (`researcher_id`) REFERENCES `researchers` (`researcher_id`) ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `system_settings` (
  `setting_key` varchar(100) NOT NULL,
  `setting_value` text DEFAULT NULL,
  `description` varchar(500) DEFAULT NULL,
  `updated_at` datetime NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  PRIMARY KEY (`setting_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET @saved_cs_client     = @@character_set_client;
SET character_set_client = utf8mb4;
CREATE TABLE `teaching_assignments` (
  `teaching_id` bigint(20) unsigned NOT NULL AUTO_INCREMENT,
  `researcher_id` bigint(20) unsigned NOT NULL,
  `institution` varchar(200) NOT NULL,
  `faculty` varchar(200) DEFAULT NULL,
  `department` varchar(200) DEFAULT NULL,
  `course_name` varchar(200) NOT NULL,
  `start_date` date DEFAULT NULL,
  `end_date` date DEFAULT NULL,
  `remarks` text DEFAULT NULL,
  `display_order` int(11) NOT NULL DEFAULT 0,
  `created_at` datetime NOT NULL DEFAULT current_timestamp(),
  `updated_at` datetime NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  `deleted_at` datetime DEFAULT NULL,
  `is_public` tinyint(1) NOT NULL DEFAULT 0,
  PRIMARY KEY (`teaching_id`),
  KEY `idx_teaching_researcher` (`researcher_id`),
  KEY `idx_teaching_course` (`course_name`),
  CONSTRAINT `fk_teaching_researcher` FOREIGN KEY (`researcher_id`) REFERENCES `researchers` (`researcher_id`) ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
SET character_set_client = @saved_cs_client;
SET TIME_ZONE=@OLD_TIME_ZONE;

SET SQL_MODE=@OLD_SQL_MODE;
SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS;
SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS;
SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT;
SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS;
SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION;
/*M!100616 SET NOTE_VERBOSITY=@OLD_NOTE_VERBOSITY */;

