-- RoomMate – Smart Food & Expense Tracker
-- MySQL 8 DDL equivalent of the SQLAlchemy models in models.py.
-- The app also creates these tables automatically on startup
-- (SQLAlchemy create_all), so running this file is optional — it is
-- provided for DBAs / manual setup / documentation.
--
-- Usage:  mysql -u root -p < schema.sql

CREATE DATABASE IF NOT EXISTS roommate
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE roommate;

CREATE TABLE IF NOT EXISTS users (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  name          VARCHAR(100) NOT NULL,
  email         VARCHAR(255) NOT NULL UNIQUE,
  phone         VARCHAR(20)  NULL,
  password_hash VARCHAR(255) NOT NULL,
  created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                         ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_users_email (email)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS rooms (
  id                   INT AUTO_INCREMENT PRIMARY KEY,
  name                 VARCHAR(120) NOT NULL,
  invite_code          VARCHAR(16)  NOT NULL UNIQUE,
  default_contribution DECIMAL(12,2) NOT NULL DEFAULT 0,
  created_by           INT NOT NULL,
  created_at           DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at           DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                                ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_rooms_invite_code (invite_code),
  CONSTRAINT fk_rooms_created_by FOREIGN KEY (created_by)
    REFERENCES users(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS room_members (
  id                   INT AUTO_INCREMENT PRIMARY KEY,
  room_id              INT NOT NULL,
  user_id              INT NOT NULL,
  role                 VARCHAR(20) NOT NULL DEFAULT 'member', -- admin | member
  monthly_contribution DECIMAL(12,2) NULL, -- NULL = room default
  is_active            BOOLEAN NOT NULL DEFAULT TRUE,
  joined_at            DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  created_at           DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at           DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                                ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_room_member (room_id, user_id),
  INDEX idx_room_members_room (room_id),
  INDEX idx_room_members_user (user_id),
  CONSTRAINT fk_members_room FOREIGN KEY (room_id) REFERENCES rooms(id),
  CONSTRAINT fk_members_user FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS monthly_budgets (
  id             INT AUTO_INCREMENT PRIMARY KEY,
  room_id        INT NOT NULL,
  month          VARCHAR(7) NOT NULL, -- YYYY-MM
  expected_total DECIMAL(12,2) NOT NULL DEFAULT 0,
  created_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                              ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_room_month_budget (room_id, month),
  INDEX idx_budgets_room (room_id),
  INDEX idx_budgets_month (month),
  CONSTRAINT fk_budgets_room FOREIGN KEY (room_id) REFERENCES rooms(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS contributions (
  id             INT AUTO_INCREMENT PRIMARY KEY,
  room_id        INT NOT NULL,
  member_user_id INT NOT NULL,
  amount         DECIMAL(12,2) NOT NULL,
  date           DATE NOT NULL,
  method         VARCHAR(30) NOT NULL DEFAULT 'Cash', -- Cash | UPI | Bank Transfer
  reference      VARCHAR(120) NULL,
  notes          TEXT NULL,
  created_by     INT NOT NULL,
  created_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                              ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_contributions_room (room_id),
  INDEX idx_contributions_member (member_user_id),
  INDEX idx_contributions_date (date),
  CONSTRAINT fk_contributions_room FOREIGN KEY (room_id) REFERENCES rooms(id),
  CONSTRAINT fk_contributions_member FOREIGN KEY (member_user_id) REFERENCES users(id),
  CONSTRAINT fk_contributions_creator FOREIGN KEY (created_by) REFERENCES users(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS expense_categories (
  id         INT AUTO_INCREMENT PRIMARY KEY,
  name       VARCHAR(80) NOT NULL UNIQUE,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                          ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_categories_name (name)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS expenses (
  id             INT AUTO_INCREMENT PRIMARY KEY,
  room_id        INT NOT NULL,
  title          VARCHAR(200) NOT NULL,
  amount         DECIMAL(12,2) NOT NULL,
  category_id    INT NOT NULL,
  date           DATE NOT NULL,
  purchased_by   INT NOT NULL,
  payment_source VARCHAR(60) NULL DEFAULT 'Room Fund',
  description    TEXT NULL,
  bill_image_url VARCHAR(500) NULL,
  created_by     INT NOT NULL,
  created_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                              ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_expenses_room (room_id),
  INDEX idx_expenses_category (category_id),
  INDEX idx_expenses_date (date),
  INDEX idx_expenses_purchaser (purchased_by),
  CONSTRAINT fk_expenses_room FOREIGN KEY (room_id) REFERENCES rooms(id),
  CONSTRAINT fk_expenses_category FOREIGN KEY (category_id)
    REFERENCES expense_categories(id),
  CONSTRAINT fk_expenses_purchaser FOREIGN KEY (purchased_by) REFERENCES users(id),
  CONSTRAINT fk_expenses_creator FOREIGN KEY (created_by) REFERENCES users(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS cooking_schedules (
  id             INT AUTO_INCREMENT PRIMARY KEY,
  room_id        INT NOT NULL,
  day_of_week    INT NOT NULL, -- 0=Monday ... 6=Sunday
  meal           VARCHAR(20) NOT NULL, -- breakfast | lunch | dinner
  member_user_id INT NOT NULL,
  created_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                              ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_cooking_slot (room_id, day_of_week, meal),
  INDEX idx_cooking_room (room_id),
  INDEX idx_cooking_member (member_user_id),
  CONSTRAINT fk_cooking_room FOREIGN KEY (room_id) REFERENCES rooms(id),
  CONSTRAINT fk_cooking_member FOREIGN KEY (member_user_id) REFERENCES users(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS notifications (
  id         INT AUTO_INCREMENT PRIMARY KEY,
  room_id    INT NOT NULL,
  user_id    INT NULL, -- NULL = room-wide
  type       VARCHAR(50) NOT NULL,
  title      VARCHAR(200) NOT NULL,
  message    TEXT NOT NULL,
  is_read    BOOLEAN NOT NULL DEFAULT FALSE,
  dedupe_key VARCHAR(160) NULL UNIQUE,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                          ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_notifications_room (room_id),
  INDEX idx_notifications_user (user_id),
  INDEX idx_notifications_type (type),
  CONSTRAINT fk_notifications_room FOREIGN KEY (room_id) REFERENCES rooms(id),
  CONSTRAINT fk_notifications_user FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB;

INSERT IGNORE INTO expense_categories (name) VALUES
  ('Vegetables'), ('Rice'), ('Groceries'), ('Chicken / Meat'), ('Milk'),
  ('Eggs'), ('Cooking Oil'), ('Gas Cylinder'), ('Snacks'), ('Other');
