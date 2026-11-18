// The tests run in Node but the app has no @types/node. This is the one Node call the tests use: read a file's bytes.
declare module 'node:fs' {
  export function readFileSync(path: URL | string): Uint8Array;
}
