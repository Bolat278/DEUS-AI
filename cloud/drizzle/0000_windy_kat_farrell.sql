CREATE TABLE `cloud_events` (
	`id` text PRIMARY KEY NOT NULL,
	`severity` text NOT NULL,
	`created` integer NOT NULL
);
--> statement-breakpoint
CREATE TABLE `cloud_meta` (
	`key` text PRIMARY KEY NOT NULL,
	`value` text NOT NULL
);
--> statement-breakpoint
CREATE TABLE `cloud_outbox` (
	`event` text NOT NULL,
	`chat` text NOT NULL,
	`message` text NOT NULL,
	`status` text DEFAULT 'pending' NOT NULL,
	`attempts` integer DEFAULT 0 NOT NULL,
	`retry` integer DEFAULT 0 NOT NULL,
	PRIMARY KEY(`event`, `chat`)
);
--> statement-breakpoint
CREATE TABLE `cloud_subscribers` (
	`chat` text PRIMARY KEY NOT NULL,
	`active` integer DEFAULT 1 NOT NULL
);
