% Whales Union 0.4.0
a = 3;
value = (a*sin((pi/2)));
fplot(@(x) (a.*sin(x)), [0,(2*pi)]);
fsurf(@(x,y) ((x.^2)+(y.^2)), [(-2),2,(-1),1]);
