import {sqliteTable,text,integer,primaryKey} from 'drizzle-orm/sqlite-core';
export const subscribers=sqliteTable('cloud_subscribers',{chat:text('chat').primaryKey(),active:integer('active').notNull().default(1)});
export const events=sqliteTable('cloud_events',{id:text('id').primaryKey(),severity:text('severity').notNull(),created:integer('created').notNull()});
export const outbox=sqliteTable('cloud_outbox',{event:text('event').notNull(),chat:text('chat').notNull(),message:text('message').notNull(),status:text('status').notNull().default('pending'),attempts:integer('attempts').notNull().default(0),retry:integer('retry').notNull().default(0)},t=>[primaryKey({columns:[t.event,t.chat]})]);
export const meta=sqliteTable('cloud_meta',{key:text('key').primaryKey(),value:text('value').notNull()});
