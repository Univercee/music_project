/**
 * The API client, one module per domain. Each module adds its endpoints to the one
 * base API (`../baseApi`), so they share a cache, tags and the session handling, and
 * a page that needs one domain does not have to know the others.
 *
 * To add a domain: a module here with `baseApi.injectEndpoints`, and a line below.
 */
export * from './access';
export * from './attempts';
export * from './auth';
export * from './authoring';
export * from './content';
export * from './feedback';
export * from './help';
export * from './moderation';
export * from './seo';
export * from './submissions';
export * from './teaching';
