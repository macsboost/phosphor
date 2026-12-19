// Host-only USB migration tests. No serial hardware or network access needed.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {prepare} from './migrate.js';

const VFS=0x200000, nvs=0x9000;
const md5=bytes=>createHash('md5').update(bytes).digest('hex');

for (const id of [5,9]) {
  const chip=id===5?'ESP32-C3':'ESP32-S3', name=id===5?'esp32c3.bin':'esp32s3.bin';
  const image=new Uint8Array(readFileSync(new URL('./firmware/'+name,import.meta.url)));
  const original=image.slice();
  original.fill(79,nvs,0xf000);
  original.fill(65,VFS,VFS+65);
  const expected=image.slice(VFS);
  expected.set(original.subarray(VFS,VFS+65),1024);
  let flash=original.slice(), writes=0, last, mac='01:02:03:04:05:06', corrupt=false;
  const loader={
    chip:{CHIP_NAME:chip,readMac:async()=>mac}, IS_STUB:true,
    async getSecurityInfo(){return {chipId:id,parsedFlags:{},flashCryptCnt:0}},
    async detectFlashSize(){return '4MB'},flashSizeBytes(){return flash.length},
    async flashMd5sum(offset,len){return md5(flash.subarray(offset,offset+len))},
    transport:{async read(){return Buffer.from(md5(last),'hex')}},
    async readFlash(address,n,progress){
      assert(address>=VFS || (address===0x8000 && n===4096));
      assert(n<=0x20000);
      last=flash.slice(address,address+n);
      progress(last,n,n);
      return last;
    },
    async writeFlash(opts){
      writes++;
      assert.equal(opts.eraseAll,false);
      assert.equal(opts.fileArray.length,1);
      const [{address,data}]=opts.fileArray;
      assert.equal(address,VFS);
      assert.deepEqual(data,expected);
      flash.set(data,address);
      if(corrupt)flash[address]^=1;
      opts.reportProgress(0,data.length,data.length);
    }
  };
  async function preserve(old,clean){
    assert.deepEqual(old,original.slice(VFS));
    assert.deepEqual(clean,image.slice(VFS));
    return {filesystem:expected.slice(),showSize:65};
  }
  const stage=override=>prepare({loader,md5,preserve,progress:()=>{},release:async()=>({image,version:'1.3.0'}),...override});
  const initial=await stage();
  const backup=initial.recovery.slice();
  const wrong=backup.slice();wrong[67]^=1;
  await assert.rejects(initial.write(wrong),/recovery file/);
  await assert.rejects(stage({backup:wrong}),/Invalid/);
  mac='11:12:13:14:15:16';
  await assert.rejects(stage({backup}),/different board/);
  mac='01:02:03:04:05:06';
  flash[0x8033]^=1;
  await assert.rejects(stage(),/partition/);
  flash[0x8033]^=1;
  flash[0x10002]^=1;
  await assert.rejects(stage(),/runtime/);
  flash[0x10002]^=1;
  flash[nvs]^=1;
  await assert.rejects(initial.write(backup),/settings changed/);
  flash[nvs]^=1;
  await assert.rejects(stage({preserve:()=>{throw Error('damaged show')}}),/damaged show/);
  assert.equal(writes,0);
  await initial.write(backup);
  assert.equal(writes,1);
  assert.deepEqual(flash.slice(0,VFS),original.slice(0,VFS));
  assert.deepEqual(flash.slice(VFS),expected);
  await assert.rejects(initial.write(backup));
  flash.fill(0xff,VFS); // simulate interruption after erase
  const repair=await stage({backup});
  await repair.write(backup);
  assert.deepEqual(flash.slice(0,VFS),original.slice(0,VFS));
  assert.deepEqual(flash.slice(VFS),expected);
  corrupt=true;
  await assert.rejects((await stage({backup})).write(backup),/did not verify/);
  console.log('PASS',chip,'VFS-only migration, backup integrity, identity checks, recovery and readback');
}
