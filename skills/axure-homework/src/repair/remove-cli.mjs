import { transformFile } from '../core/io.mjs';
import { removeFromPage } from './remove.mjs';

export function runRemove(options, defaultPage, args = process.argv.slice(2), modeUsage = '') {
    const [src, dst, page = defaultPage] = args;
    if (!src || !dst || !page || args.length > 3) {
        const pageArg = defaultPage ? `[pageName=${defaultPage}]` : '<pageName>';
        console.error(`用法：node ${process.argv[1]} <src> <dst> ${modeUsage}${pageArg}`);
        process.exitCode = 2;
        return;
    }
    try {
        const output = transformFile(src, dst, buffer => removeFromPage(buffer, page, options));
        console.log(JSON.stringify({ page, ...options, output }));
    } catch (error) {
        console.error(error.message);
        process.exitCode = 1;
    }
}
