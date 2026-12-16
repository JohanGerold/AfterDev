const fs=require('fs'),assert=require('assert/strict');
const code=fs.readFileSync('reference/AfterDev-Lab.html','utf8').split('<script>')[1].split('</script>')[0];
const els={build:{value:'fallback'},account:{value:'off'}};
const document={getElementById:id=>els[id]??={}};
eval(code+`
for (const [build,off,on] of [['fallback','PASSFAIL','PASSPASS'],['client','FAILFAIL','PASSPASS'],['sim','FAILFAIL','FAILFAIL']]){
 for(const [account,expected] of [['off',off],['on',on],['unknown','BLOCKEDBLOCKED']]){
 els.build.value=build;els.account.value=account;run();
 const x=historyLog.at(-1);assert.equal(x.a.status+x.b.status,expected);assert.equal(x.b.agencyAvailable,false);
 assert(els.results.innerHTML.includes(x.outcome));
 }}
assert.equal(historyLog.length,10);console.log('All 9 combinations passed');
`);

