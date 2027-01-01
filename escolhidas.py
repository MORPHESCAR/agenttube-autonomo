import sys; sys.path.insert(0,'blog'); import foto_real as f
for n,t,i in (("estudo-genesis-1","sunrise ocean clouds",1751455),("estudo-genesis-7","ark noah",929117),("estudo-genesis-9","rainbow sky clouds",5962082),("o-peso-de-segurar-tudo-quando-jesus-pede-para-soltar","open hand sky",3452582)):
    assert f.garantir(n,[t],i), n
