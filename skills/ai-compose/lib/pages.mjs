// 整数档位使 pdfinfo 的显示精度不易改变命令行和复查选择的分辨率。
export function previewSize(width, height) {
  if (width > 0 && height > 0) {
    for (const dpi of [144,120,96,72,60,48,36,24,18,12,9,6,4,3,2,1]) {
      const w=Math.ceil(width*dpi/72), h=Math.ceil(height*dpi/72)
      if (w*h <= 8_388_608 && Math.max(w,h)<=8192) return { dpi,w,h }
    }
  }
  throw Error(`预览尺寸无效或过大 ${width} × ${height} pt`)
}

export function inkPixels(rgb) {
  let count=0
  for(let i=0;i<rgb.length;i+=3)if(rgb[i]!==255||rgb[i+1]!==255||rgb[i+2]!==255)count++
  return count
}
