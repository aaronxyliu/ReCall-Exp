import assert from 'node:assert/strict';
import fs from 'node:fs';
import {registerHooks} from 'node:module';

const fd = fs.openSync(process.env.RQ1_EVENTS, 'wx');
globalThis.rq1Event = (kind, data) => fs.writeSync(fd, JSON.stringify({kind,...data})+'\n');
registerHooks({load(url,context,next) {
  const result = next(url,context);
  if (!url.endsWith('/components/pipeline/index.mjs') && !url.endsWith('/src/workflow/run.mjs')) return result;
  let code = Buffer.from(result.source).toString('utf8');
  function replace(from,to) {
    assert.equal(code.split(from).length,2,from);
    code = code.replace(from,to);
  }
  if (url.endsWith('/components/pipeline/index.mjs')) {
    replace('if(!astMatch(sourceFunction.code,bm.get(bundleId).code,{minifiedSource:sourceCode}))continue;',`
      const tAst=performance.now(), matched=astMatch(sourceFunction.code,bm.get(bundleId).code,{minifiedSource:sourceCode});
      rq1Event('ast',{round,sourceId,bundleId,matched,ms:performance.now()-tAst});
      if(!matched)continue;`);
    replace("const [sv]=await vector([sourceFunction],'source')","const tEmbed=performance.now();const [sv]=await vector([sourceFunction],'source')");
    replace('const ranked=eligible.map','const tRank=performance.now();const ranked=eligible.map');
    replace('for(const {id,score} of ranked.slice(0,o.topK)){',`rq1Event('ranking',{round,sourceId,ranked,poolSize:entries.length,ms:performance.now()-tRank,embeddingMs:tRank-tEmbed});for(const {id,score} of ranked.slice(0,o.topK)){`);
    replace('const result=priorCheck?', 'const tModel=performance.now();const result=priorCheck?');
    replace("     if(!['accept','reject','invalid','error'].includes(result.verdict))", "rq1Event('validation',{round,sourceId,bundleId:id,verdict:result.verdict,ms:performance.now()-tModel});if(!['accept','reject','invalid','error'].includes(result.verdict))");
  } else {
    replace('const value=fn();if(value!==null)',"const t=performance.now();const value=fn();rq1Event('stage',{name,ms:performance.now()-t});if(value!==null)");
  }
  return {...result,source:code};
}});
