// Laesst Node die TypeScript-Quellen direkt ausfuehren: Importe ohne Endung bekommen ".ts".
import { registerHooks } from 'node:module'
registerHooks({ resolve: (name, context, next) => next(name.startsWith('.') && !/\.\w+$/.test(name) ? `${name}.ts` : name, context) })
