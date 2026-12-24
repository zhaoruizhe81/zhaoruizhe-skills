import { PDFDocument,pushGraphicsState,popGraphicsState,translate } from 'pdf-lib'
import { copyPrivateData,normalizeCff } from './resources.mjs'
import { drawText, embedFonts } from './typography.mjs'
import { clipVector, drawVector } from './appearance.mjs'
import { drawImage } from './images.mjs'
export { prepareFonts } from './typography.mjs'

function *visibleTexts(nodes){
  for(const node of nodes.toReversed()){
    if(!node.visible)continue
    if(node.children)yield*visibleTexts(node.children)
    else if(node.type==='text')yield node
  }
}

export async function pdfBytes(scene,font,native){
  const pdf=await PDFDocument.create({updateMetadata:false})
  const textures=new Map(),texts=[...visibleTexts(scene.layers)]
  let embedded
  for(const board of scene.boards??[scene.board]){
    const {width,height,x=0,y=0}=board
    const page=pdf.addPage([width,height])
    if(!embedded)embedded=await embedFonts(pdf,page,font,texts)
    else for(const {key,subset} of embedded.values())page.node.setFontDictionary(key,subset.ref)
    if(x||y)page.pushOperators(translate(-x,y))
    async function draw(nodes){
      for(const node of nodes.toReversed()){
        if(!node.visible)continue
        if(node.children&&!node.clipGroup){await draw(node.children);continue}
        page.pushOperators(pushGraphicsState())
        if(node.clipGroup){
          clipVector(page,node.children[0],height)
          await draw(node.children.slice(1))
        }else if(node.type==='raster')await drawImage(page,node,height,textures)
        else if(node.type==='text')drawText(page,node,height,embedded)
        else drawVector(page,node,height)
        page.pushOperators(popGraphicsState())
      }
    }
    await draw(scene.layers)
  }
  if(embedded)await normalizeCff(pdf)
  if(native!=null)await copyPrivateData(pdf,pdf.getPage(0),native)
  return pdf.save({useObjectStreams:false,addDefaultPage:false})
}
