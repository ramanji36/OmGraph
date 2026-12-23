package com.om.omgraph;
import java.io.*;import java.util.*;
public class H{public static void main(String[] a)throws Exception{SyncCore c=new SyncCore();String cloud=System.getenv().getOrDefault("CLOUD","");BufferedReader r=new BufferedReader(new InputStreamReader(System.in,"UTF-8"));PrintStream o=new PrintStream(System.out,true,"UTF-8");Base64.Decoder d=Base64.getDecoder();String l;
while((l=r.readLine())!=null){String[] p=l.split("\t",-1);try{String b=c.exchange(p[0],cloud,p[1],true,new String(d.decode(p[2]),"UTF-8"));o.println("ok\t"+c.host+"\t"+Base64.getEncoder().encodeToString(b.getBytes("UTF-8")));}catch(SyncCore.WrongCode e){o.println("err\tcode");}catch(Exception e){o.println("err\toffline");}}}}
